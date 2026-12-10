import json
from datetime import datetime, timezone

import httpx
import pytest

from app.services.macro_analysis import (
    CFTC_CONTEXT_MAX_CHARS,
    MacroAnalysisResponse,
    SUPPORTED_SYMBOLS,
    _evidence,
    _macro_provider_config,
    _readiness_gaps,
    _validate_citations,
)
from app.services.macro_sources import (
    CFTC_URL,
    _fetch_source_data,
    _get_limited_text,
    _parse_calendar_datetime,
    cftc_market_kind,
    parse_cftc_rows,
    parse_calendar_xml,
    parse_treasury_csv,
)
from app.models.macro import (
    MacroBrief,
    MacroCalendarEvent,
    MacroObservation,
    MacroSourceStatus,
)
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
            "market_and_exchange_names": "U.S. DOLLAR INDEX - ICE FUTURES U.S.",
            "report_date_as_yyyy_mm_dd": "2026-12-01T00:00:00.000",
            "lev_money_positions_long": "70",
            "lev_money_positions_short": "90",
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
        {
            "market_and_exchange_names": "GOLD - NEW YORK MERCANTILE EXCHANGE",
            "report_date_as_yyyy_mm_dd": "2026-12-01T00:00:00.000",
            "lev_money_positions_long": "500",
            "lev_money_positions_short": "100",
        },
    ]

    observations = parse_cftc_rows(rows)

    assert {item["payload"]["market"] for item in observations} == {
        "GOLD - COMMODITY EXCHANGE INC.",
        "U.S. DOLLAR INDEX - ICE FUTURES U.S.",
    }
    gold = next(item for item in observations if "GOLD" in item["payload"]["market"])
    usd_index = next(
        item for item in observations if "DOLLAR INDEX" in item["payload"]["market"]
    )
    assert gold["value"] == 40.0
    assert gold["payload"]["open_interest"] == "1000"
    assert gold["observed_at"] == datetime(2026, 12, 1, tzinfo=timezone.utc)
    assert usd_index["value"] == -20.0
    assert cftc_market_kind("GOLD - COMEX") == "gold"
    assert (
        cftc_market_kind("U.S. DOLLAR INDEX - ICE FUTURES U.S.")
        == "usd_dollar_index"
    )
    assert cftc_market_kind("GOLD - NEW YORK MERCANTILE EXCHANGE") is None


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


@pytest.mark.asyncio
async def test_cftc_request_filters_markets_and_selects_only_needed_fields(monkeypatch):
    import app.services.macro_sources as sources

    captured = {}

    async def fake_get_limited_text(client, url, params=None):
        if url == CFTC_URL:
            captured.update(params or {})
            return "[]"
        if "treasury.gov" in url:
            return 'Date,"2 Yr","10 Yr"\n'
        return "<weeklyevents/>"

    monkeypatch.setattr(sources, "_get_limited_text", fake_get_limited_text)
    await _fetch_source_data()

    assert "GOLD" in captured["$where"]
    assert "DOLLAR INDEX" in captured["$where"]
    assert "market_and_exchange_names" in captured["$select"]
    assert int(captured["$limit"]) <= 100


def test_macro_evidence_caps_cftc_context_and_drops_unrelated_markets():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = Session(engine)
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    try:
        for index in range(12):
            db.add(
                MacroObservation(
                    source="cftc",
                    series=f"cot:gold:{index}",
                    value=1.0,
                    unit="contracts",
                    observed_at=now,
                    fetched_at=now,
                    source_url="https://publicreporting.cftc.gov/",
                    quality="official",
                    payload={
                        "market": "GOLD - COMEX " + ("x" * 5000),
                        "long": 10,
                        "short": 5,
                    },
                )
            )
        db.add(
            MacroObservation(
                source="cftc",
                series="cot:nasdaq",
                value=1.0,
                unit="contracts",
                observed_at=now,
                fetched_at=now,
                source_url="https://publicreporting.cftc.gov/",
                quality="official",
                payload={"market": "NASDAQ-100"},
            )
        )
        db.commit()

        items, _ = _evidence(db)
        cftc_items = [item for item in items if item["source"] == "cftc"]

        assert cftc_items
        cftc_context = json.dumps(
            cftc_items, separators=(",", ":"), ensure_ascii=True
        )
        assert len(cftc_context) <= CFTC_CONTEXT_MAX_CHARS
        assert all(
            item["series"] == "cot:gold:leveraged_money_net"
            for item in cftc_items
        )
        assert all(len(item["payload"]["market"]) <= 128 for item in cftc_items)
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


def test_macro_provider_allows_only_configured_free_endpoints(monkeypatch):
    from app.config import settings

    monkeypatch.setattr(
        settings,
        "MACRO_API_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    monkeypatch.setattr(settings, "MACRO_API_KEY", "test-gemini-key")
    monkeypatch.setattr(settings, "MACRO_MODEL", "gemini-3.8-flash")
    monkeypatch.setattr(settings, "MACRO_FALLBACK_MODEL", "gemini-3.5-flash-lite")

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
    monkeypatch.setattr(analysis, "MAX_MACRO_RETRIES", 0)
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


def _successful_macro_response():
    content = json.dumps(
        {
            "briefs": [
                {
                    "symbol": symbol,
                    "bias": "neutral",
                    "regime": "unknown",
                    "summary": "The supplied evidence does not establish a directional view.",
                    "drivers": [
                        {
                            "evidence_ids": ["o:1"],
                            "direction": "neutral",
                            "statement": "Available evidence is mixed.",
                        }
                    ],
                    "conflicts": [],
                }
                for symbol in SUPPORTED_SYMBOLS
            ]
        }
    )
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}}]},
    )


def _macro_analysis_database():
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
    return engine, db


@pytest.mark.asyncio
@pytest.mark.parametrize("status_code", [429, 503])
async def test_macro_retries_transient_provider_responses(monkeypatch, status_code):
    from app.config import settings
    import app.services.macro_analysis as analysis

    engine, db = _macro_analysis_database()
    monkeypatch.setattr(
        settings,
        "MACRO_API_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    )
    monkeypatch.setattr(settings, "MACRO_API_KEY", "test-gemini-key")
    monkeypatch.setattr(settings, "MACRO_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "MACRO_FALLBACK_MODEL", "gemini-3.8-flash")
    responses = [status_code, 200]
    request_models = []

    def handler(request):
        request_models.append(json.loads(request.content)["model"])
        status = responses.pop(0)
        return httpx.Response(status) if status != 200 else _successful_macro_response()

    delays = []

    async def no_wait(delay):
        delays.append(delay)

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        analysis.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        ),
    )
    monkeypatch.setattr(analysis.asyncio, "sleep", no_wait)
    try:
        assert await analysis.generate_macro_briefs(db) == len(SUPPORTED_SYMBOLS)
        assert request_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash-lite"]
        assert delays == [1.0]
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.mark.asyncio
@pytest.mark.parametrize("primary_status", [404, 503])
async def test_macro_uses_free_fallback_when_primary_model_is_unavailable(
    monkeypatch, primary_status
):
    from app.config import settings
    import app.services.macro_analysis as analysis

    engine, db = _macro_analysis_database()
    monkeypatch.setattr(
        settings,
        "MACRO_API_BASE_URL",
        "https://generativelanguage.googleapis.com/v1beta/openai",
    )
    monkeypatch.setattr(settings, "MACRO_API_KEY", "test-gemini-key")
    monkeypatch.setattr(settings, "MACRO_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setattr(settings, "MACRO_FALLBACK_MODEL", "gemini-3.8-flash")
    request_models = []

    def handler(request):
        model = json.loads(request.content)["model"]
        request_models.append(model)
        if model == "gemini-3.5-flash-lite":
            return httpx.Response(primary_status)
        return _successful_macro_response()

    delays = []

    async def no_wait(delay):
        delays.append(delay)

    real_async_client = httpx.AsyncClient
    monkeypatch.setattr(
        analysis.httpx,
        "AsyncClient",
        lambda **kwargs: real_async_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        ),
    )
    monkeypatch.setattr(analysis.asyncio, "sleep", no_wait)
    try:
        assert await analysis.generate_macro_briefs(db) == len(SUPPORTED_SYMBOLS)
        primary_attempts = 3 if primary_status == 503 else 1
        assert request_models == (
            ["gemini-3.5-flash-lite"] * primary_attempts + ["gemini-3.8-flash"]
        )
        assert delays == ([1.0, 2.0] if primary_status == 503 else [])
        assert {
            brief.model for brief in db.query(MacroBrief).all()
        } == {"gemini-3.8-flash"}
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()
