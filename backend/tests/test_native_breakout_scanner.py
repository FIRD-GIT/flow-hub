from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pandas as pd
import pytest

from app.config import Settings
from app.models.macro import MacroBrief
from app.models.paper_trade import PaperTrade
from app.routers import algobars
from app.services import trading_bot
from app.services.native_breakout_scanner import detect_latest_breakout
from app.tasks import native_breakout_tasks
from app.tasks import scheduler as scheduler_module


def breakout_frame(now: datetime, *, current_bar_open=False) -> pd.DataFrame:
    last_open = pd.Timestamp(now).floor("15min")
    if not current_bar_open:
        last_open -= pd.Timedelta(minutes=15)
    index = pd.date_range(end=last_open, periods=60, freq="15min")
    frame = pd.DataFrame(
        {
            "high": [101.0] * len(index),
            "low": [99.0] * len(index),
            "close": [100.0] * len(index),
        },
        index=index,
    )
    frame.iloc[-1, frame.columns.get_loc("high")] = 103.0
    frame.iloc[-1, frame.columns.get_loc("close")] = 102.0
    return frame


def test_detects_closed_breakout_with_previous_swing_stop_and_two_r_target():
    now = datetime(2026, 1, 1, 12, 7, tzinfo=timezone.utc)
    signal = detect_latest_breakout(breakout_frame(now), now=now)

    assert signal is not None
    assert signal.price == 102.0
    expected_atr = (13 * 2.0 + 4.0) / 14
    expected_stop = 99.0 - 0.5 * expected_atr
    assert signal.stop_loss == pytest.approx(expected_stop)
    assert signal.take_profit == pytest.approx(
        signal.price + 2 * (signal.price - signal.stop_loss)
    )
    assert signal.candle_timestamp.endswith("Z")


def test_native_scanner_is_disabled_by_default(monkeypatch):
    monkeypatch.delenv("ENABLE_NATIVE_BREAKOUT_SCANNER", raising=False)
    assert Settings(_env_file=None).ENABLE_NATIVE_BREAKOUT_SCANNER is False


def test_native_scanner_job_registration_requires_explicit_enable(monkeypatch):
    class FakeScheduler:
        running = False

        def __init__(self):
            self.job_ids = []

        def add_job(self, _func, **options):
            self.job_ids.append(options["id"])

        def start(self):
            pass

    scheduler = FakeScheduler()
    monkeypatch.setattr(scheduler_module, "scheduler", scheduler)
    monkeypatch.setattr(
        scheduler_module.settings,
        "ENABLE_NATIVE_BREAKOUT_SCANNER",
        False,
    )
    scheduler_module.start_scheduler()
    assert "native_xauusd_breakout" not in scheduler.job_ids

    scheduler = FakeScheduler()
    monkeypatch.setattr(scheduler_module, "scheduler", scheduler)
    monkeypatch.setattr(
        scheduler_module.settings,
        "ENABLE_NATIVE_BREAKOUT_SCANNER",
        True,
    )
    scheduler_module.start_scheduler()
    assert "native_xauusd_breakout" in scheduler.job_ids


def test_requires_a_new_cross_and_a_closed_candle():
    now = datetime(2026, 1, 1, 12, 7, tzinfo=timezone.utc)
    already_above = breakout_frame(now)
    already_above.iloc[-2, already_above.columns.get_loc("high")] = 102.0
    already_above.iloc[-2, already_above.columns.get_loc("close")] = 102.0
    already_above.iloc[-1, already_above.columns.get_loc("high")] = 104.0
    already_above.iloc[-1, already_above.columns.get_loc("close")] = 104.0
    assert detect_latest_breakout(already_above, now=now) is None

    incomplete = breakout_frame(now, current_bar_open=True)
    assert detect_latest_breakout(incomplete, now=now) is None


@pytest.mark.asyncio
async def test_scanner_routes_through_idempotent_paper_pipeline(monkeypatch, db_session):
    now = datetime.now(timezone.utc)
    frame = breakout_frame(now)
    monkeypatch.setattr(
        native_breakout_tasks,
        "get_ohlc",
        AsyncMock(return_value=frame),
    )
    monkeypatch.setattr(native_breakout_tasks, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(algobars.settings, "PAPER_RISK_PCT", 0.015)
    monkeypatch.setattr(algobars.settings, "PAPER_STARTING_BALANCE", 10000.0)
    monkeypatch.setattr(algobars.settings, "MAX_DAILY_LOSSES", 1)
    monkeypatch.setattr(algobars.settings, "PAPER_DEFAULT_CONTRACT_MULTIPLIER", 1.0)
    notified_trade_ids = []
    monkeypatch.setattr(
        algobars,
        "send_paper_trade_in_thread",
        notified_trade_ids.append,
    )
    db_session.add(
        MacroBrief(
            symbol="XAUUSD",
            bias="bullish",
            regime="risk_on",
            status="watch",
            summary="Current bullish macro context",
            evidence=[],
            missing_inputs=[],
            generated_at=now,
            valid_until=now + timedelta(hours=4),
            model="test",
            actionable=False,
        )
    )
    db_session.commit()

    first = await native_breakout_tasks.run_native_breakout_scan()
    duplicate = await native_breakout_tasks.run_native_breakout_scan()

    assert first["status"] == "paper_trade_recorded"
    assert duplicate["status"] == "duplicate"
    trade = db_session.query(PaperTrade).one()
    assert trade.risk_pct == pytest.approx(0.015)
    assert trade.source_event_id
    assert notified_trade_ids == [trade.id]


@pytest.mark.asyncio
async def test_yahoo_ohlc_fetches_when_redis_is_unavailable(monkeypatch):
    class FakeTicker:
        def __init__(self, _symbol):
            pass

        def history(self, **_kwargs):
            index = pd.date_range("2026-01-01", periods=2, freq="15min")
            index.name = "Datetime"
            return pd.DataFrame(
                {
                    "Open": [1.0, 1.1],
                    "High": [1.2, 1.3],
                    "Low": [0.9, 1.0],
                    "Close": [1.1, 1.2],
                    "Volume": [10, 11],
                },
                index=index,
            )

    monkeypatch.setattr(trading_bot, "redis_client", None)
    monkeypatch.setattr(trading_bot.yf, "Ticker", FakeTicker)

    result = await trading_bot.get_yf_ohlc("XAUUSD", "15m", "60d")

    assert result is not None
    assert list(result["close"]) == [1.1, 1.2]
