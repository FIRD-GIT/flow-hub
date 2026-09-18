"""Append test classes to test_stage2_assumptions.py."""
import os

path = os.path.join(os.path.dirname(__file__), "..", "backend", "tests", "test_stage2_assumptions.py")

extra = """
class TestPerInstrumentCosts:
    def test_different_costs(self, monkeypatch):
        p = load_instrument_profiles()
        prof = {s: p[s] for s in ["XAUUSD", "BTCUSD"]}
        t = BASE + timedelta(minutes=15 * 25)
        patch_candidates(monkeypatch, {"XAUUSD": {t: "long"}, "BTCUSD": {t: "long"}})
        dx = rows(); dx[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        db = rows(); db[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        r = run_backtest(
            {"XAUUSD": frame(dx), "BTCUSD": frame(db)},
            cfg(["XAUUSD", "BTCUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=prof,
        )
        ts = [t for t in r["trades"] if t.get("filled_entry") is not None]
        assert len(ts) >= 2
        x = next(t for t in ts if t.get("symbol") == "XAUUSD")
        b = next(t for t in ts if t.get("symbol") == "BTCUSD")
        assert x["total_fee"] != b["total_fee"]

    def test_fee_fields(self, monkeypatch):
        p = load_instrument_profiles()
        prof = {"XAUUSD": p["XAUUSD"]}
        patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        d = rows(); d[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        r = run_backtest(
            {"XAUUSD": frame(d)},
            cfg(["XAUUSD"], allow_same_candle_entry_exit=True),
            instrument_profiles=prof,
        )
        t = next(t for t in r["trades"] if t.get("filled_entry") is not None)
        assert "entry_fee" in t and "exit_fee" in t
        assert t["total_fee"] == pytest.approx(t["entry_fee"] + t["exit_fee"])


class TestSessionFilters:
    def test_blocks_outside(self, monkeypatch):
        p = load_instrument_profiles()
        prof = {"XAUUSD": p["XAUUSD"]}
        patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=180): "long"}})
        d = rows(); d[13] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        r = run_backtest(
            {"XAUUSD": frame(d)},
            cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=prof,
        )
        assert r["signal_flow"]["accepted_setups"] == 0

    def test_allows_inside(self, monkeypatch):
        p = load_instrument_profiles()
        prof = {"XAUUSD": p["XAUUSD"]}
        patch_candidates(monkeypatch, {"XAUUSD": {BASE + timedelta(minutes=780): "long"}})
        d = rows(60); d[53] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        r = run_backtest(
            {"XAUUSD": frame(d)},
            cfg(["XAUUSD"], session_filter=True),
            instrument_profiles=prof,
        )
        assert r["signal_flow"]["accepted_setups"] == 1


class TestAssumptionsManifest:
    def test_manifest(self, monkeypatch):
        p = load_instrument_profiles()
        prof = {"BTCUSD": p["BTCUSD"]}
        patch_candidates(monkeypatch, {"BTCUSD": {BASE + timedelta(minutes=15 * 25): "long"}})
        d = rows(); d[26] = {"open": 100, "high": 111, "low": 94, "close": 100, "volume": 1}
        r = run_backtest(
            {"BTCUSD": frame(d)},
            cfg(["BTCUSD"]),
            instrument_profiles=prof,
        )
        assert "assumptions_manifest" in r
        m = r["assumptions_manifest"]
        assert "instrument_profiles" in m and "BTCUSD" in m["instrument_profiles"]
        assert m["instrument_profiles"]["BTCUSD"]["fee_percent_per_side"] == p["BTCUSD"].fee_percent_per_side


class TestPerInstrumentRiskLimits:
    def test_instrument_limits(self):
        i = InstrumentRiskLimits(
            max_daily_loss_percent=1.0,
            max_concurrent_open_risk_percent=1.0,
            max_open_positions_per_symbol=1,
            risk_percent_per_trade=0.3,
        )
        assert i.max_daily_loss_percent == 1.0
        assert i.risk_percent_per_trade == 0.3

    def test_global_defaults(self):
        g = GlobalRiskLimits()
        assert g.max_daily_loss_percent == 2.0
        assert g.max_open_positions_per_symbol == 1
"""

with open(path, "a") as f:
    f.write(extra)
print("Part 2 appended")
