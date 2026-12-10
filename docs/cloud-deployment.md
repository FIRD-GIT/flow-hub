# Private Oracle host deployment

This deployment runs the existing FastAPI, PostgreSQL, Redis, Next.js, and single-process APScheduler stack on one Docker host. It is intentionally private: PostgreSQL and Redis have no published ports, the application proxy binds only to `127.0.0.1:8080`, and Tailscale Serve is the only documented remote entry point. The application has no user authentication, so do not expose it through a public IP, reverse proxy, or Tailscale Funnel.

The GitHub deployment workflow is manual and reaches the host through an ephemeral Tailscale GitHub runner. It builds images sequentially on the Oracle host, applies Alembic migrations before starting the API, and waits for service health. Compose resource limits are tuned for the 1 GiB `VM.Standard.E2.1.Micro`: runtime containers have a combined hard memory ceiling of 816 MiB, use bounded swap, and PostgreSQL/Redis have reduced working sets. This leaves about 208 MiB of physical memory outside the container limits for the OS and Docker. The one-shot migration container is capped at 192 MiB. The frontend build's Node heap is capped at 512 MiB, and its production heap at 128 MiB.

These are containment limits, not a guarantee that the full clipping workload is reliable on a 1 GiB host. A video transcription or render can be slow or exceed the backend's memory cap, and the 4 GiB swapfile can cause severe disk-I/O stalls. The 12 GiB Ampere A1 remains the recommended host for sustained clipping. Image builds run one at a time and are not covered by runtime container limits. The workflow does not publish images or copy server secrets into GitHub.

## Oracle host setup

1. For sustained clipping, use an Ubuntu ARM64 Oracle VM with at least 12 GiB RAM and enough persistent block storage for PostgreSQL, media, and model files. A 1 GiB E2.1.Micro can be used only as a constrained smoke-test host; install Docker Engine with the Compose v2 plugin and Tailscale.
2. Keep the application ports closed in the Oracle security list and host firewall. Permit SSH only over the Tailscale interface; the GitHub runner must reach TCP 22 through the tailnet.
3. Join the VM to the tailnet and assign it the tag `tag:flowhub-server`. Enable MagicDNS. Add an access rule allowing `tag:flowhub-deployer` to reach this host on TCP 22 only.
4. Configure Tailscale workload identity federation for the GitHub repository with the `auth_keys` scope and `tag:flowhub-deployer`. The [Tailscale GitHub Action guide](https://tailscale.com/docs/integrations/github/github-action) documents the setup.
5. Add the deployment SSH public key to the VM user's `authorized_keys`. Record the VM's SSH host key while connected over Tailscale; do not use `ssh-keyscan` at deployment time.

## GitHub deployment settings

Configure these under the repository's `production` environment. Restrict the environment's allowed deployment branches to `flowhub-cloud-migration` (or the approved release branch) and require an owner review if GitHub environment protection is available:

| Kind | Name | Value |
|---|---|---|
| Variable | `ORACLE_TAILSCALE_HOST` | VM MagicDNS name or Tailscale IP |
| Variable | `ORACLE_SSH_USER` | Non-root VM account with Docker Compose access |
| Secret | `TS_OAUTH_CLIENT_ID` | Tailscale workload identity client ID |
| Secret | `TS_AUDIENCE` | Tailscale workload identity audience |
| Secret | `ORACLE_SSH_PRIVATE_KEY` | Private key matching the VM's authorized key |
| Secret | `ORACLE_SSH_KNOWN_HOSTS` | Verified SSH host-key line for the configured hostname |

Never put private keys, API keys, database passwords, or the `.env` file in the repository or chat.

## First deployment

Run **Actions → Deploy private Flow Hub host → Run workflow** on the release branch. The first run creates `~/flowhub/shared/.env` from `deploy/cloud.env.example` and stops before starting services. Edit that file directly on the VM, set restrictive permissions (`chmod 600`), and rerun the workflow.

Generate separate values for `POSTGRES_PASSWORD`, `SECRET_KEY`, and `PAPER_RISK_CONFIG_TOKEN` with `openssl rand -hex 32`. Use the same database password in `POSTGRES_PASSWORD` and the password component of `DATABASE_URL`; hexadecimal values avoid URL-encoding ambiguity. Set `CORS_ORIGINS` to the VM's Tailscale HTTPS origin, with no trailing slash. Enter the configured paper-control token in the Trading page when using protected manual controls; it is held in page memory only and is not saved to browser storage.

Macro model configuration is deliberately restricted to verified free-tier endpoints/models:

- **OpenRouter (default):** set `MACRO_API_BASE_URL=https://openrouter.ai/api/v1`, provide `MACRO_API_KEY` or reuse `OPENROUTER_API_KEY`, and choose a model ID ending in `:free`.
- **Google AI Studio:** set `MACRO_API_BASE_URL=https://generativelanguage.googleapis.com/v1beta/openai`, set `MACRO_API_KEY` to the AI Studio API key, and use `MACRO_MODEL=gemini-3.5-flash-lite` with `MACRO_FALLBACK_MODEL=gemini-3.8-flash`. Both models are allowlisted free-tier Gemini models. Confirm the Google project remains on the free tier; do not enable paid billing for this workload.

If the key is empty, source ingestion still runs and model briefs are skipped. The provider call has a bounded timeout, redirects are disabled, and only the two HTTPS API origins above are accepted. HTTP 429 responses are recorded as `rate_limited` and return normally so APScheduler can continue; there is no automatic paid-provider fallback. OpenRouter model IDs not ending in `:free`, other Gemini model IDs, and unknown API endpoints are blocked.

Official provider references: [Gemini OpenAI compatibility](https://aistudio.google.com/docs/openai), [Gemini 3.5 Flash-Lite model/pricing](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), [Gemini 3.8 Flash model/pricing](https://aistudio.google.com/docs/models/gemini-3.8-flash), and [OpenRouter free models](https://openrouter.ai/models?max_price=0).

After the workflow reports healthy services, enable private HTTPS access on the VM:

```sh
sudo tailscale serve --bg 8080
sudo tailscale serve status
```

Tailscale Serve terminates HTTPS and forwards tailnet traffic to the loopback-only proxy. Use the HTTPS URL it reports for `CORS_ORIGINS`, then rerun deployment to apply the backend CORS configuration. The frontend calls `/api` on the same origin, so it does not need a separately configured public API URL. See the [Tailscale Serve reference](https://tailscale.com/docs/reference/tailscale-cli/serve).

## Runtime and data safeguards

- Keep exactly one backend container and one Uvicorn worker. APScheduler, stream polling, and clipping job locks are process-local; multiple backend replicas can duplicate work.
- `DATABASE_SCHEMA_MODE=none` prevents application startup from changing the schema. The one-shot `migrate` service must succeed before the backend starts.
- PostgreSQL, Redis, renders, and Whisper model files use named persistent volumes. Each deployment writes a PostgreSQL dump under `~/flowhub/backups` before applying migrations; copy backups to separate storage. Do not downgrade after writing new application data unless the downgrade has been reviewed for data loss.
- Live capture, external publishing, and paper execution remain disabled by default. Cloud Compose honors `PAPER_EXECUTE` from the server `.env` and defaults it to `false`; explicitly setting it to `true` only permits the standalone OANDA practice runner, which is not launched by the backend container and uses OANDA's practice environment. Only process footage the account is authorized to use; keep publication behind the application's explicit approval flow.
- Macro briefs are research context, not trading signals. The existing 15-minute signal scan remains separate and does not become an order-execution service through this deployment.
- The AlgoBars alert receiver records macro-aligned alerts in Flow Hub's paper ledger only; it does not connect to a broker or place orders. The cloud app is private behind Tailscale Serve, so AlgoBars cannot reach its webhook endpoint. Keep it disconnected until a narrowly scoped inbound connectivity method is approved; do not expose the app publicly. See `docs/trading-scope.md` for the required webhook and risk-config secrets and the market-data limitations.
- The single-host deployment has no distributed scheduler lock or high-availability failover. Do not scale it horizontally.

Create an additional manual database backup at any time:

```sh
mkdir -p "$HOME/flowhub/backups"
docker compose -f "$HOME/flowhub/releases/<release-sha>/docker-compose.cloud.yml" \
  exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' \
  > "$HOME/flowhub/backups/flowhub-$(date -u +%Y%m%dT%H%M%SZ).sql"
```

Keep backups outside the PostgreSQL data volume and copy them to separate storage. Verify a restore periodically using a disposable database before relying on a backup.

## Current limitation

This repository contains the deployment configuration, but no Oracle VM, tailnet, or deployment credentials are available in the development workspace. The workflow cannot deploy until the host and GitHub/Tailscale settings above are configured.
