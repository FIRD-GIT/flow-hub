from datetime import datetime, timezone

import httpx
import pytest

from app.services.macro_analysis import (
    MacroAnalysisResponse,
    SUPPORTED_SYMBOLS,
    _macro_provider_config,
    _readiness_gaps,
    _validate_citations,
)
from app.services.macro_sources import (
    _get_limited_text,
    _parse_calendar_datetime,
    parse_cftc_rows,
    parse_calendar_xml,
    parse_treasury_csv,
)
from app.models.macro import MacroCalendarEvent, MacroObservation, MacroSourceStatus
from app.database import Base
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


def test_treasury_parser_keeps_official_two_and_ten_year_values():
    observations = parse_treasury_csv(
        'Date,"2 Yr","10 Yr"\n'
        "12/08/2026,4.83,5.01\n"
        "12/07/2026,N/A,5.00\n"
    )

    assert [(item["series"], item["value"]) for item in observations] == [
        ("treasury_2y", 4.83),
        ("treasury_10y", 5.01),
        ("treasury_10y", 5.0),
    ]
    assert observations[0]["observed_at"] == datetime(2026, 12, 8, tzinfo=timezone.utc)


def test_cftc_parser_uses_latest_relevant_report_and_net_positions():
    rows = [
        {
            "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
            "report_date_as_yyyy_mm_dd": "2026-12-01T00:00:00.000",
            "lev_money_positions_long": "120",
            "lev_money_positions_short": "80",
            "open_interest_all": "1000",
        },
        {
            "market_and_exchange_names": "GOLD - COMMODITY EXCHANGE INC.",
            "report_date_as_yyyy_mm_dd": "2026-11-24T00:00:00.000",
            "lev_money_positions_long": "100",
            "lev_money_positions_short": "80",
        },
        {
            "market_and_exchange_names": "UNRELATED MARKET",
            "report_date_as_yyyy_mm_dd": "2026-12-01T00:00:00.000",
            "lev_money_positions_long": "200",
            "lev_money_positions_short": "50",
        },
    ]

    observations = parse_cftc_rows(rows)

    assert len(observations) == 1
    assert observations[0]["value"] == 40.0
    assert observations[0]["payload"]["open_interest"] == "1000"
    assert observations[0]["observed_at"] == datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_calendar_parser_keeps_actual_forecast_and_previous_values():
    event_xml = """
    <weeklyevents>
      <event>
      <title><![CDATA[Consumer Price Index]]></title>
      <country><![CDATA[USD]]></country>
      <date><![CDATA[12-10-2026]]></date>
      <time><![CDATA[8:30am]]></time>
      <impact><![CDATA[High]]></impact>
      <actual><![CDATA[0.3%]]></actual>
      <forecast><![CDATA[0.2%]]></forecast>
      <previous><![CDATA[0.1%]]></previous>
      </event>
    </weeklyevents>
    """

    event = parse_calendar_xml(event_xml)[0]

    assert event["actual"] == "0.3%"
    assert event["forecast"] == "0.2%"
    assert event["previous"] == "0.1%"
    assert _parse_calendar_datetime(event) == datetime(
        2026, 12, 10, 13, 30, tzinfo=timezone.utc
    )


def test_macro_brief_rejects_unknown_evidence_ids():
    brief = {
        "briefs": [
            {
                "symbol": symbol,
                "bias": "neutral",
                "regime": "unknown",
                "summary": "Insufficient evidence for a directional view.",
                "drivers": [
                    {
                        "evidence_ids": ["o:1"],
                        "direction": "neutral",
                        "statement": "The input is not sufficient.",
                    }
                ],
                "conflicts": [],
            }
            for symbol in SUPPORTED_SYMBOLS
        ]
    }

    response = MacroAnalysisResponse.model_validate(brief)

    try:
        _validate_citations(response, {})
    except ValueError as error:
        assert str(error) == "unknown_evidence_reference"
    else:
        raise AssertionError("unknown citations must fail closed")


def test_macro_readiness_rejects_missing_sources_and_accepts_fresh_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = Session(engine)
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    try:
        assert len(_readiness_gaps(db, now)) == 5
        observations = [
            ("treasury", "treasury_2y", now),
            ("treasury", "treasury_10y", now),
            ("yahoo_finance", "dxy_close", now),
            ("cftc", "cot:GOLD:leveraged_money_net", now),
        ]
        for source, series, observed_at in observations:
            db.add(
                MacroObservation(
                    source=source,
                    series=series,
                    value=1.0,
                    unit="test",
                    observed_at=observed_at,
                    fetched_at=now,
                    source_url="https://example.invalid/source",
                    quality="test",
                )
            )
        db.add(
            MacroCalendarEvent(
                source="faireconomy",
                external_id="test-event",
                title="Test event",
                scheduled_date="2026-12-10",
                fetched_at=now,
                source_url="https://example.invalid/calendar",
            )
        )
        db.commit()
        assert _readiness_gaps(db, now) == []
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.mark.asyncio
async def test_source_response_size_is_bounded(monkeypatch):
    import app.services.macro_sources as sources

    monkeypatch.setattr(sources, "MAX_RESPONSE_BYTES", 5)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, content=b"123456"))
    async with httpx.AsyncClient(transport=transport) as client:
        with pytest.raises(ValueError, match="response_too_large"):
            await _get_limited_text(client, "https://example.invalid/feed")


def test_macro_provider_allows_only_configured_free_endpoints(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(
        settings,
        "MACRO_API_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    monkeypatch.setattr(settings, "MACRO_API_KEY", "test-gemini-key")
    monkeypatch.setattr(settings, "MACRO_MODEL", "gemini-3.8-flash")

    assert _macro_provider_config() == (
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        "test-gemini-key",
        None,
    )

    monkeypatch.setattr(settings, "MACRO_API_BASE_URL", "https://example.com/v1")
    assert _macro_provider_config() == (None, None, "blocked_endpoint")

    monkeypatch.setattr(
        settings,
        "MACRO_API_BASE_URL",
        "https://openrouter.ai/api/v1",
    )
    monkeypatch.setattr(settings, "MACRO_MODEL", "paid-model")
    assert _macro_provider_config() == (None, None, "blocked_paid_model")


@pytest.mark.asyncio
async def test_macro_rate_limit_is_recorded_without_raising(monkeypatch):
    from app.config import settings
    import app.services.macro_analysis as analysis

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = Session(engine)
    now = datetime.now(timezone.utc)
    db.add(
        MacroObservation(
            source="treasury",
            series="treasury_10y",
            value=4.0,
            unit="percent",
            observed_at=now,
            fetched_at=now,
            source_url="https://home.treasury.gov/",
            quality="official",
        )
    )
    db.commit()
    monkeypatch.setattr(settings, "MACRO_API_BASE_URL", "https://openrouter.ai/api/v1")
    monkeypatch.setattr(settings, "MACRO_API_KEY", "test-key")
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    monkeypatch.setattr(
        settings, "MACRO_MODEL", "meta-llama/llama-3.2-3b-instruct:free"
    )
    transport = httpx.MockTransport(lambda request: httpx.Response(429))
    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        analysis.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(transport=transport, **kwargs),
    )

    try:
        assert await analysis.generate_macro_briefs(db) == 0
        status = db.query(MacroSourceStatus).filter_by(source="openrouter_macro").one()
        assert status.status == "rate_limited"
        assert status.error_code == "http_429"
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
