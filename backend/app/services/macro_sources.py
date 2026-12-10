import asyncio
import csv
import hashlib
import html
import io
import json
import logging
import math
import re
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.models.macro import MacroCalendarEvent, MacroObservation, MacroSourceStatus

logger = logging.getLogger("flow.macro.sources")

FAECONOMY_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
TREASURY_URL = (
    "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/"
    "daily-treasury-rates.csv/all/{month}"
)
CFTC_GOLD_URL = "https://publicreporting.cftc.gov/resource/72hh-3qpy.json"
CFTC_USD_INDEX_URL = "https://publicreporting.cftc.gov/resource/gpe5-46if.json"
YAHOO_DXY_URL = "https://finance.yahoo.com/quote/DX-Y.NYB/history"
CFTC_GOLD_WHERE = (
    "upper(market_and_exchange_names) like '%GOLD%' AND "
    "(upper(market_and_exchange_names) like '%COMEX%' OR "
    "upper(market_and_exchange_names) like '%COMMODITY EXCHANGE%')"
)
CFTC_USD_INDEX_WHERE = "upper(market_and_exchange_names) like '%DOLLAR INDEX%'"
CFTC_GOLD_SELECT = (
    "market_and_exchange_names,report_date_as_yyyy_mm_dd,"
    "m_money_positions_long_all,m_money_positions_short_all,open_interest_all,"
    "yyyy_report_week_ww"
)
CFTC_USD_INDEX_SELECT = (
    "market_and_exchange_names,report_date_as_yyyy_mm_dd,"
    "lev_money_positions_long,lev_money_positions_short,open_interest_all,"
    "yyyy_report_week_ww"
)
FED_MONETARY_RSS_URL = "https://www.federalreserve.gov/feeds/press_monetary.xml"
GOOGLE_NEWS_RSS_URL = "https://news.google.com/rss/search"
GOOGLE_NEWS_RSS_PARAMS = {
    "q": (
        "(gold OR \"US dollar\" OR Treasury OR Federal Reserve OR inflation "
        "OR sanctions OR conflict OR war)"
    ),
    "hl": "en-US",
    "gl": "US",
    "ceid": "US:en",
}
YAHOO_GOLD_URL = "https://finance.yahoo.com/quote/GC=F/history"
MAX_RESPONSE_BYTES = 2_000_000
SOURCE_TIMEOUT_SECONDS = 15
MAX_RSS_ITEMS = 10
MAX_RSS_TITLE_CHARS = 255
MAX_RSS_DESCRIPTION_CHARS = 400
CFTC_MAX_AGE_DAYS = 14
EASTERN = ZoneInfo("America/New_York")


def cftc_market_kind(market: str) -> str | None:
    normalized = re.sub(r"[^A-Z0-9]+", " ", market.upper()).strip()
    tokens = set(normalized.split())
    is_comex_gold = (
        "GOLD" in tokens
        and "MICRO" not in tokens
        and (
            "COMEX" in tokens
            or {"COMMODITY", "EXCHANGE"}.issubset(tokens)
        )
    )
    is_usd_index = (
        " U S DOLLAR INDEX " in f" {normalized} "
        or " US DOLLAR INDEX " in f" {normalized} "
    )
    if is_comex_gold:
        return "gold"
    if is_usd_index:
        return "usd_dollar_index"
    return None


def is_relevant_cftc_market(market: str) -> bool:
    return cftc_market_kind(market) is not None


def parse_treasury_csv(content: str) -> list[dict]:
    observations = []
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames or not {"Date", "2 Yr", "10 Yr"}.issubset(reader.fieldnames):
        raise ValueError("invalid_treasury_csv_schema")
    for row in reader:
        try:
            observed = datetime.strptime(row["Date"], "%m/%d/%Y").replace(tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            continue
        for label, series in (("2 Yr", "treasury_2y"), ("10 Yr", "treasury_10y")):
            raw_value = str(row.get(label) or "").strip()
            if not raw_value or raw_value.upper() == "N/A":
                continue
            try:
                value = float(raw_value)
            except ValueError:
                continue
            if not math.isfinite(value):
                continue
            observations.append({
                "series": series,
                "value": value,
                "unit": "percent",
                "observed_at": observed,
                "payload": {"tenor": label},
            })
    return observations


def parse_cftc_rows(rows: list[dict]) -> list[dict]:
    dated_rows = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        market = row.get("market_and_exchange_names")
        if not isinstance(market, str) or not is_relevant_cftc_market(market):
            continue
        report_date = row.get("report_date_as_yyyy_mm_dd")
        if not isinstance(report_date, str) or not report_date:
            continue
        try:
            observed = datetime.fromisoformat(report_date.replace("Z", "+00:00"))
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
        except (TypeError, ValueError):
            continue
        dated_rows.append(
            (row, observed.astimezone(timezone.utc), cftc_market_kind(market))
        )
    if not dated_rows:
        return []

    latest_by_market = {}
    for _, observed, market_kind in dated_rows:
        latest_by_market[market_kind] = max(
            observed, latest_by_market.get(market_kind, observed)
        )
    observations = []
    for row, observed, market_kind in dated_rows:
        market = row.get("market_and_exchange_names")
        if observed != latest_by_market[market_kind]:
            continue
        if market_kind == "gold":
            long_field = "m_money_positions_long_all"
            short_field = "m_money_positions_short_all"
            category = "managed_money"
        else:
            long_field = "lev_money_positions_long"
            short_field = "lev_money_positions_short"
            category = "leveraged_money"
        try:
            long_positions = int(row[long_field])
            short_positions = int(row[short_field])
        except (KeyError, TypeError, ValueError):
            continue
        observations.append({
            "series": f"cot:{market}:{category}_net",
            "value": float(long_positions - short_positions),
            "unit": "contracts",
            "observed_at": observed.astimezone(timezone.utc),
            "payload": {
                "market": market,
                "long": long_positions,
                "short": short_positions,
                "open_interest": row.get("open_interest_all"),
                "report_week": row.get("yyyy_report_week_ww"),
                "category": category,
            },
        })
    return observations


def parse_cftc_response(content: str) -> list[dict]:
    rows = json.loads(content)
    if not isinstance(rows, list):
        raise ValueError("invalid_cftc_json_schema")
    return parse_cftc_rows(rows)


def _rss_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].lower()


def _rss_child_text(element, names: set[str]) -> str:
    for child in element:
        if _rss_local_name(child.tag) in names:
            return (child.text or child.attrib.get("href", "")).strip()
    return ""


def _parse_rss_datetime(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def parse_rss_feed(content: str) -> list[dict]:
    if re.search(r"<!\s*(DOCTYPE|ENTITY)\b", content, re.IGNORECASE):
        raise ValueError("rss_dtd_not_allowed")
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise ValueError("invalid_rss_xml") from error

    observations = []
    entries = [
        item
        for item in root.iter()
        if _rss_local_name(item.tag) in {"item", "entry"}
    ]
    for entry in entries[:MAX_RSS_ITEMS]:
        title = _rss_child_text(entry, {"title"})
        if not title:
            continue
        description = _rss_child_text(entry, {"description", "summary"})
        description = re.sub(r"<[^>]*>", " ", html.unescape(description))
        description = re.sub(r"\s+", " ", description).strip()
        published = _parse_rss_datetime(
            _rss_child_text(entry, {"pubdate", "published", "updated", "date"})
        )
        if published is None:
            continue

        link = _rss_child_text(entry, {"link"})
        try:
            parsed_link = urlsplit(link)
        except ValueError:
            parsed_link = None
        article_url = (
            link
            if parsed_link and parsed_link.scheme == "https" and parsed_link.hostname
            else ""
        )
        title = title[:MAX_RSS_TITLE_CHARS]
        identity = article_url or f"{title}|{published.isoformat()}"
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()[:32]
        observations.append(
            {
                "series": f"headline:{digest}",
                "value": None,
                "unit": "headline",
                "observed_at": published,
                "published_at": published,
                "source_url": article_url,
                "payload": {
                    "title": title,
                    "description": description[:MAX_RSS_DESCRIPTION_CHARS],
                    "url": article_url,
                },
            }
        )
    return observations


def parse_calendar_xml(content: str) -> list[dict]:
    try:
        root = ElementTree.fromstring(content)
    except ElementTree.ParseError as error:
        raise ValueError("invalid_calendar_xml") from error
    events = []
    for node in root.findall(".//event"):
        values = {
            name: (node.findtext(name) or "").strip()
            for name in (
                "title", "country", "date", "time", "impact",
                "actual", "forecast", "previous",
            )
        }
        if not all(values[name] for name in ("title", "country", "date", "time", "impact")):
            continue
        try:
            event_date = datetime.strptime(values["date"], "%m-%d-%Y").date()
        except ValueError:
            continue
        events.append({
            "title": values["title"],
            "country": values["country"],
            "date": event_date,
            "time": values["time"],
            "impact": values["impact"],
            "actual": values["actual"] or None,
            "forecast": values["forecast"] or None,
            "previous": values["previous"] or None,
        })
    return events


def _upsert_observations(
    db: Session,
    source: str,
    source_url: str,
    quality: str,
    observations: list[dict],
    fetched_at: datetime,
) -> int:
    for item in observations:
        record = (
            db.query(MacroObservation)
            .filter_by(
                source=source,
                series=item["series"],
                observed_at=item["observed_at"],
            )
            .one_or_none()
        )
        if record is None:
            record = MacroObservation(
                source=source,
                series=item["series"],
                observed_at=item["observed_at"],
            )
            db.add(record)
        record.value = item["value"]
        record.unit = item["unit"]
        record.fetched_at = fetched_at
        record.published_at = item.get("published_at")
        record.source_url = item.get("source_url") or source_url
        record.quality = quality
        record.payload = item.get("payload")
    return len(observations)


def _source_status(
    db: Session,
    source: str,
    status: str,
    records_count: int,
    error_code: str | None = None,
    succeeded: bool = False,
) -> None:
    now = datetime.now(timezone.utc)
    record = db.query(MacroSourceStatus).filter_by(source=source).one_or_none()
    if record is None:
        record = MacroSourceStatus(source=source)
        db.add(record)
    record.status = status
    record.checked_at = now
    record.records_count = records_count
    record.error_code = error_code
    if succeeded:
        record.succeeded_at = now


async def _get_limited_text(
    client: httpx.AsyncClient, url: str, params: dict | None = None
) -> str:
    chunks = []
    size = 0
    async with client.stream("GET", url, params=params) as response:
        response.raise_for_status()
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > MAX_RESPONSE_BYTES:
                raise ValueError("response_too_large")
            chunks.append(chunk)
        return b"".join(chunks).decode(response.encoding or "utf-8")


def _error_code(error: Exception) -> str:
    if isinstance(error, httpx.TimeoutException):
        return "timeout"
    if isinstance(error, httpx.RequestError):
        return "network_error"
    if isinstance(error, httpx.HTTPStatusError):
        return f"http_{error.response.status_code}"
    if isinstance(error, ValueError):
        return str(error)[:50]
    return "source_error"


def _parse_calendar_datetime(event: dict) -> datetime | None:
    event_date = event.get("date")
    time_value = event.get("time")
    if not isinstance(time_value, str):
        return None
    match = re.fullmatch(r"(\d{1,2}):(\d{2})(am|pm)", time_value.strip(), re.IGNORECASE)
    if not event_date or not match:
        return None
    hour = int(match.group(1))
    minute = int(match.group(2))
    period = match.group(3).lower()
    if hour < 1 or hour > 12 or minute > 59:
        return None
    hour = hour % 12 + (12 if period == "pm" else 0)
    return datetime(
        event_date.year, event_date.month, event_date.day, hour, minute, tzinfo=EASTERN
    ).astimezone(timezone.utc)


def _upsert_calendar_events(db: Session, events: list[dict], fetched_at: datetime) -> int:
    for event in events:
        event_date = event.get("date")
        title = event.get("title")
        if not isinstance(event_date, date) or not isinstance(title, str) or not title:
            continue
        external_id = hashlib.sha256(
            "|".join(
                (
                    title,
                    str(event.get("country") or ""),
                    event_date.isoformat(),
                    str(event.get("time") or ""),
                )
            ).encode("utf-8")
        ).hexdigest()
        record = (
            db.query(MacroCalendarEvent)
            .filter_by(source="faireconomy", external_id=external_id)
            .one_or_none()
        )
        if record is None:
            record = MacroCalendarEvent(source="faireconomy", external_id=external_id)
            db.add(record)
        record.title = title[:255]
        record.country = event.get("country")
        record.impact = event.get("impact")
        record.scheduled_at = _parse_calendar_datetime(event)
        record.scheduled_date = event_date.isoformat()
        record.scheduled_time = event.get("time")
        record.actual = event.get("actual")
        record.forecast = event.get("forecast")
        record.previous = event.get("previous")
        record.fetched_at = fetched_at
        record.source_url = FAECONOMY_URL
        record.payload = {"provider": "secondary calendar feed"}
    return len(events)


async def _fetch_source_data() -> dict[str, tuple[str, list[dict]] | Exception]:
    async with httpx.AsyncClient(
        timeout=SOURCE_TIMEOUT_SECONDS,
        follow_redirects=False,
        headers={"User-Agent": "FLOW-Hub/1.0 (macro research; contact: project owner)"},
    ) as client:
        month = datetime.now(timezone.utc).strftime("%Y%m")
        treasury_url = TREASURY_URL.format(month=month)
        results = await asyncio.gather(
            _get_limited_text(
                client,
                treasury_url,
                params={
                    "_format": "csv",
                    "field_tdr_date_value_month": month,
                    "type": "daily_treasury_yield_curve",
                },
            ),
            _get_limited_text(
                client,
                CFTC_GOLD_URL,
                params={
                    "$where": CFTC_GOLD_WHERE,
                    "$select": CFTC_GOLD_SELECT,
                    "$limit": "100",
                    "$order": "report_date_as_yyyy_mm_dd DESC",
                },
            ),
            _get_limited_text(
                client,
                CFTC_USD_INDEX_URL,
                params={
                    "$where": CFTC_USD_INDEX_WHERE,
                    "$select": CFTC_USD_INDEX_SELECT,
                    "$limit": "100",
                    "$order": "report_date_as_yyyy_mm_dd DESC",
                },
            ),
            _get_limited_text(client, FAECONOMY_URL),
            _get_limited_text(client, FED_MONETARY_RSS_URL),
            _get_limited_text(
                client,
                GOOGLE_NEWS_RSS_URL,
                params=GOOGLE_NEWS_RSS_PARAMS,
            ),
            return_exceptions=True,
        )

    parsed: dict[str, tuple[str, list[dict]] | Exception] = {}
    parsers = {
        "treasury": (treasury_url, lambda text: parse_treasury_csv(text)),
        "cftc": (CFTC_GOLD_URL, parse_cftc_response),
        "cftc_usd_index": (CFTC_USD_INDEX_URL, parse_cftc_response),
        "faireconomy": (FAECONOMY_URL, parse_calendar_xml),
        "fed_rss": (FED_MONETARY_RSS_URL, parse_rss_feed),
        "news_rss": (GOOGLE_NEWS_RSS_URL, parse_rss_feed),
    }
    for source, result in zip(parsers, results):
        if isinstance(result, Exception):
            parsed[source] = result
            continue
        url, parser = parsers[source]
        try:
            parsed[source] = (url, parser(result))
        except Exception as error:
            parsed[source] = error
    return parsed


async def update_macro_sources(db: Session) -> dict[str, int]:
    fetched_at = datetime.now(timezone.utc)
    source_data = await _fetch_source_data()
    counts: dict[str, int] = {}
    qualities = {
        "treasury": "official",
        "cftc": "official",
        "cftc_usd_index": "official",
        "fed_rss": "official",
        "news_rss": "secondary",
    }
    for source, result in source_data.items():
        if isinstance(result, Exception):
            _source_status(
                db, source, "error", 0, error_code=_error_code(result)
            )
            logger.warning("Macro source failed source=%s code=%s", source, _error_code(result))
            counts[source] = 0
            continue
        source_url, records = result
        stale_data = False
        if source == "faireconomy":
            count = _upsert_calendar_events(db, records, fetched_at)
            status = "healthy" if count else "empty"
        else:
            if source in {"cftc", "cftc_usd_index"}:
                fresh_after = fetched_at - timedelta(days=CFTC_MAX_AGE_DAYS)
                fresh_records = [
                    item
                    for item in records
                    if item["observed_at"] >= fresh_after
                ]
                stale_data = bool(records) and not fresh_records
                records = fresh_records
            count = _upsert_observations(
                db,
                source,
                source_url,
                qualities.get(source, "aggregator"),
                records,
                fetched_at,
            )
            status = "stale" if stale_data else "healthy" if count else "empty"
        _source_status(
            db,
            source,
            status,
            count,
            error_code="stale_data" if stale_data else None,
            succeeded=bool(count),
        )
        counts[source] = count

    from app.services.trading_bot import get_yf_ohlc

    yahoo_sources = (
        ("yahoo_finance", "DXY", "dxy_close", "index_points", YAHOO_DXY_URL),
        (
            "yahoo_gold",
            "XAUUSD",
            "gc_futures_close",
            "USD/ounce",
            YAHOO_GOLD_URL,
        ),
    )
    for source, symbol, series, unit, source_url in yahoo_sources:
        try:
            frame = await get_yf_ohlc(symbol, timeframe="1d", period="30d")
            if frame is None or frame.empty:
                raise ValueError("no_data")
            observations = []
            for index, row in frame.tail(30).iterrows():
                observed = (
                    index.to_pydatetime()
                    if hasattr(index, "to_pydatetime")
                    else index
                )
                if observed.tzinfo is None:
                    observed = observed.replace(tzinfo=timezone.utc)
                close = float(row["close"])
                if not math.isfinite(close):
                    continue
                observations.append(
                    {
                        "series": series,
                        "value": close,
                        "unit": unit,
                        "observed_at": observed.astimezone(timezone.utc),
                        "payload": {"provider": "Yahoo Finance"},
                    }
                )
            if not observations:
                raise ValueError("no_valid_rows")
            count = _upsert_observations(
                db, source, source_url, "aggregator", observations, fetched_at
            )
            _source_status(
                db, source, "healthy", count, succeeded=bool(count)
            )
            counts[source] = count
        except Exception as error:
            code = _error_code(error)
            _source_status(db, source, "error", 0, error_code=code)
            logger.warning("Macro source failed source=%s code=%s", source, code)
            counts[source] = 0

    db.commit()
    return counts
