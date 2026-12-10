import json
from datetime import datetime, timedelta, timezone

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
    CFTC_GOLD_URL,
    CFTC_USD_INDEX_URL,
    _fetch_source_data,
    _get_limited_text,
    _parse_calendar_datetime,
    cftc_market_kind,
    parse_cftc_rows,
    parse_calendar_xml,
    parse_rss_feed,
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
            "m_money_positions_long_all": "120",
            "m_money_positions_short_all": "80",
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
            "m_money_positions_long_all": "100",
            "m_money_positions_short_all": "80",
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
    assert cftc_market_kind("MICRO GOLD - COMMODITY EXCHANGE INC.") is None
    assert cftc_market_kind("GOLD - NEW YORK MERCANTILE EXCHANGE") is None
    assert gold["payload"]["category"] == "managed_money"
    assert usd_index["payload"]["category"] == "leveraged_money"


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
        initial_gaps = _readiness_gaps(db, now)
        assert any("CFTC positioning" in gap for gap in initial_gaps)
        assert any("GC=F" in gap for gap in initial_gaps)
        assert any("headlines" in gap for gap in initial_gaps)
        observations = [
            ("treasury", "treasury_2y", now),
            ("treasury", "treasury_10y", now),
            ("yahoo_finance", "dxy_close", now),
            ("yahoo_gold", "gc_futures_close", now),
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
            MacroObservation(
                source="cftc",
                series="cot:GOLD:managed_money_net",
                value=1.0,
                unit="contracts",
                observed_at=now,
                fetched_at=now,
                source_url="https://publicreporting.cftc.gov/",
                quality="official",
                payload={"market": "GOLD - COMMODITY EXCHANGE INC."},
            )
        )
        db.add(
            MacroObservation(
                source="fed_rss",
                series="headline:test",
                value=None,
                unit="headline",
                observed_at=now,
                published_at=now,
                fetched_at=now,
                source_url="https://www.federalreserve.gov/",
                quality="official",
                payload={"title": "Fed policy update"},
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
        assert any("headlines" in gap for gap in _readiness_gaps(db, now))
        db.add(
            MacroObservation(
                source="news_rss",
                series="headline:news-test",
                value=None,
                unit="headline",
                observed_at=now,
                published_at=now,
                fetched_at=now,
                source_url="https://news.google.com/",
                quality="secondary",
                payload={"title": "Gold market update"},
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
        if url in {CFTC_GOLD_URL, CFTC_USD_INDEX_URL}:
            captured[url] = params or {}
            return "[]"
        if "treasury.gov" in url:
            return 'Date,"2 Yr","10 Yr"\n'
        return "<weeklyevents/>"

    monkeypatch.setattr(sources, "_get_limited_text", fake_get_limited_text)
    await _fetch_source_data()

    gold_query = captured[CFTC_GOLD_URL]
    usd_index_query = captured[CFTC_USD_INDEX_URL]
    assert "GOLD" in gold_query["$where"]
    assert "COMEX" in gold_query["$where"]
    assert "m_money_positions_long_all" in gold_query["$select"]
    assert "DOLLAR INDEX" in usd_index_query["$where"]
    assert "lev_money_positions_long" in usd_index_query["$select"]
    assert int(gold_query["$limit"]) <= 100
    assert int(usd_index_query["$limit"]) <= 100


def test_rss_parser_bounds_headlines_and_rejects_unsafe_links():
    feed = """<rss><channel>
      <item>
        <title>Rate outlook &amp; gold</title>
        <link>https://news.example/story</link>
        <pubDate>Thu, 10 Dec 2026 12:00:00 GMT</pubDate>
        <description><![CDATA[<b>Yield update</b> with context.]]></description>
      </item>
      <item>
        <title>Unsafe link</title>
        <link>javascript:alert(1)</link>
        <pubDate>Thu, 10 Dec 2026 12:01:00 GMT</pubDate>
      </item>
    </channel></rss>"""

    observations = parse_rss_feed(feed)

    assert len(observations) == 2
    assert observations[0]["payload"]["title"] == "Rate outlook & gold"
    assert observations[0]["payload"]["description"] == "Yield update with context."
    assert observations[0]["source_url"] == "https://news.example/story"
    assert observations[1]["source_url"] == ""


def test_rss_parser_rejects_entity_declarations():
    with pytest.raises(ValueError, match="rss_dtd_not_allowed"):
        parse_rss_feed(
            '<!DOCTYPE rss [<!ENTITY x "x">]><rss><channel></channel></rss>'
        )


@pytest.mark.asyncio
async def test_macro_source_update_persists_rss_cftc_and_yahoo_observations(
    monkeypatch,
):
    import pandas as pd
    import app.services.macro_sources as sources
    import app.services.trading_bot as trading_bot

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = Session(engine)
    now = datetime.now(timezone.utc)
    frame = pd.DataFrame(
        [{"close": 4200.0}],
        index=pd.DatetimeIndex([now]),
    )
    feed_item = {
        "series": "headline:fed",
        "value": None,
        "unit": "headline",
        "observed_at": now,
        "published_at": now,
        "source_url": "https://news.example/fed",
        "payload": {"title": "Fed policy news", "description": "Policy outlook"},
    }

    async def fake_fetch_source_data():
        return {
            "treasury": ("https://treasury.example", []),
            "cftc": (
                CFTC_GOLD_URL,
                [{
                    "series": "cot:GOLD:managed_money_net",
                    "value": 20.0,
                    "unit": "contracts",
                    "observed_at": now,
                    "payload": {
                        "market": "GOLD - COMMODITY EXCHANGE INC.",
                        "category": "managed_money",
                    },
                }],
            ),
            "cftc_usd_index": (CFTC_USD_INDEX_URL, []),
            "faireconomy": (sources.FAECONOMY_URL, []),
            "fed_rss": (sources.FED_MONETARY_RSS_URL, [feed_item]),
            "news_rss": (sources.GOOGLE_NEWS_RSS_URL, []),
        }

    async def fake_yahoo_ohlc(*args, **kwargs):
        return frame

    monkeypatch.setattr(sources, "_fetch_source_data", fake_fetch_source_data)
    monkeypatch.setattr(trading_bot, "get_yf_ohlc", fake_yahoo_ohlc)

    try:
        counts = await sources.update_macro_sources(db)
        persisted_sources = {
            row.source for row in db.query(MacroObservation).all()
        }
        persisted_fed = (
            db.query(MacroObservation)
            .filter_by(source="fed_rss")
            .one()
        )

        assert counts["cftc"] == 1
        assert counts["fed_rss"] == 1
        assert counts["yahoo_finance"] == 1
        assert counts["yahoo_gold"] == 1
        assert {"cftc", "fed_rss", "yahoo_finance", "yahoo_gold"} <= persisted_sources
        assert persisted_fed.published_at.replace(tzinfo=timezone.utc) == now
        assert persisted_fed.source_url == "https://news.example/fed"
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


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

        items, _ = _evidence(db, now=now)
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


def test_macro_evidence_limits_recent_headlines_and_excludes_stale_items():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    db = Session(engine)
    now = datetime(2026, 12, 10, tzinfo=timezone.utc)
    try:
        for index in range(8):
            published_at = now - timedelta(days=8) if index == 7 else now
            db.add(
                MacroObservation(
                    source="news_rss",
                    series=f"headline:{index}",
                    value=None,
                    unit="headline",
                    observed_at=published_at,
                    published_at=published_at,
                    fetched_at=now,
                    source_url="https://news.example/story",
                    quality="secondary",
                    payload={
                        "title": f"Headline {index}",
                        "description": "d" * 1000,
                        "url": "https://news.example/story",
                    },
                )
            )
        db.commit()

        items, _ = _evidence(db, now=now)
        headlines = [item for item in items if item["source"] == "news_rss"]

        assert len(headlines) == 6
        assert all(len(item["payload"]["description"]) <= 400 for item in headlines)
        assert all(item["published_at"] == now.isoformat() for item in headlines)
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
