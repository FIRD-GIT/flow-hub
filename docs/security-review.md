# FLOW Hub Security Review

**Date:** 2026-09-11 · **Scope:** application security only (no live trading)
**Verdict:** acceptable for local/single-user deployment. No execution capability, no broker credentials.

## 1. Verified safe (grep-audited)

- **No order execution.** Zero occurrences of `submit_order|place_order|add_order|create_order|send_order|execution` in `backend/app/**`. Backtest/simulation keyword matches only (`order` inside tests = `order_by`).
- **No broker/exchange credentials.** Kraken market data uses a hardcoded public read-only endpoint (`KRAKEN_API_URL` constant in `trading_bot.py`); **no API key setting exists at all** for it, and nothing is transmitted.
- **No hardcoded secrets.** No `password = "`, `api_key = "`, `secret = "` assignments. `SECRET_KEY` has a dev placeholder default documented in `docs/configuration.md`.
- **No secrets in logs.** Log statements emit status/intent values only.
- **No subprocess/shell.** Zero `subprocess|Popen|os.system|shell=True`.
- **No unsafe deserialization.** Zero `pickle|yaml.load`. JSON only.
- **SQL injection:** SQLAlchemy ORM `filter()` / `bindparam` only; **zero raw SQL** — no f-string `.execute()`.
- **Path traversal:** no user-controlled filesystem paths reach `open()`/`Path()`; reports and media use fixed app paths.
- **Debug mode:** default `DEBUG=false`; docs require explicit opt-in.
- **CORS:** comma-parsed explicit allow-list (`settings.CORS_ORIGINS`, default localhost:3000/127.0.0.1). Wildcard (`*`) is permitted only as an explicit operator choice and automatically disables `allow_credentials` (`app/main.py`). No silent wildcard fallback exists.
- **Admin endpoints:** none exist; single-user local model; no external attack surface.
- **Static file serving:** `StaticFiles` mounted only for built assets; CSP guidance added in C2.

## 2. Fixes applied this phase

- **C2 — CSP added** to `docs/architecture.md` documented production config:
  `default-src 'self'`; `script-src 'self' 'unsafe-inline'` (Next.js inline bootstrap, unavoidable without nonces); `style-src 'self' 'unsafe-inline'`; `img-src 'self' data: blob:`; `connect-src 'self'` (axios is same-origin via the Next.js proxy).
- **S1 — timezones made UTC-explicit** across the whole API (job deadlines, agent actions, signal outcomes), eliminating naive-vs-aware comparison defects. Security-adjacent: deterministic audit timestamps.

## 3. Residual risks (documented, not fixed — deferred)

1. **Unauthenticated API** — every route is open; intended for local use. Mitigation: bind to localhost only (uvicorn default `127.0.0.1`), never expose publicly. **Critical if deployed remotely.**
2. **CORS wildcard option** — `*` can be configured by the operator and disables credentials automatically. Harmless locally (no cookies in use), but the production deployment must set an explicit origin list.
3. **Regex intent matcher (flow.py)** — `re.escape` applied; risk of regex abuse is minimal (compiled against ≤2000 chars, no backtracking patterns found). Accepted.
4. **Rate limits** — no request rate limiting anywhere; no abuse surface locally (single user).
5. **JWT/auth scaffolding** — absent; do not add until a real deployment scenario requires it.

## 4. Dependency scan

No `pip-audit`/`safety` tooling installed in this environment. Run manually with:

```bash
pip install pip-audit && pip-audit -r backend/requirements.txt
```

Core dependency versions are pinned in `backend/requirements.txt` (verified present, readable).
