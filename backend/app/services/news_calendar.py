"""News calendar module for C2 daemon.

Fetches and parses the Forex Factory weekly calendar, checks for news blackout
windows around high-impact USD events, and caches results locally.
"""

import json
import logging
import os
import re
import time
from datetime import datetime, date, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("c2_news")

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

CACHE_DIR = Path(__file__).resolve().parent.parent / "reports"
CACHE_FILE = CACHE_DIR / "news_cache.json"
CACHE_TTL_SECONDS = 4 * 3600  # 4 hours

FAECONOMY_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"


def _ensure_cache_dir():
    CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _events_to_serializable(events: list[dict]) -> list[dict]:
    """Convert event dicts with date objects to JSON-serializable format."""
    result = []
    for e in events:
        result.append({
            "title": e.get("title"),
            "country": e.get("country"),
            "date": str(e.get("date")) if e.get("date") else None,
            "time": e.get("time"),
            "impact": e.get("impact"),
        })
    return result


def _events_from_serializable(events: list[dict]) -> list[dict]:
    """Restore event dicts from JSON-serializable format."""
    result = []
    for e in events:
        date_str = e.get("date")
        event_date = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else None
        result.append({
            "title": e.get("title"),
            "country": e.get("country"),
            "date": event_date,
            "time": e.get("time"),
            "impact": e.get("impact"),
        })
    return result


def _load_cache() -> list[dict] | None:
    """Load cache from disk. Returns list of events or None if missing/expired."""
    try:
        if CACHE_FILE.exists():
            data = json.loads(CACHE_FILE.read_text())
            if time.time() - data.get("_fetched_at", 0) < CACHE_TTL_SECONDS:
                events = _events_from_serializable(data.get("events", []))
                return events
            else:
                log.info("news_cache: expired, re-fetching")
                return None
    except Exception as e:
        log.warning(f"news_cache: failed to load cache: {e}")
    return None


def _save_cache(events: list[dict]):
    """Save events to cache disk with TTL timestamp."""
    _ensure_cache_dir()
    data = {"events": _events_to_serializable(events), "_fetched_at": time.time()}
    CACHE_FILE.write_text(json.dumps(data, indent=2))


def fetch_weekly_calendar(fixture_path: str | Path | None = None) -> list[dict]:
    """Fetch the weekly Forex Factory calendar and parse events.

    Returns a list of event dicts with keys: title, country, date, time, impact.
    Cache is used if available and not expired; otherwise the live URL is fetched.

    If a fixture_path is provided, that local XML file is parsed instead of
    fetching from the network (useful for testing).
    """
    # If a fixture_path is explicitly provided, bypass cache and read fixture
    if fixture_path is not None:
        xml_path = Path(fixture_path)
        if not xml_path.exists():
            log.warning(f"news_cache: fixture not found: {fixture_path}")
            return []
        xml_content = xml_path.read_text(encoding="utf-8")
        log.info(f"news_cache: parsed fixture from {fixture_path}")
        events = _parse_calendar_xml(xml_content)
        # Do NOT save fixture to live cache
        return events

    # Try cache first (only when no fixture provided)
    cached = _load_cache()
    if cached is not None:
        log.info(f"news_cache: using cached {len(cached)} events")
        return cached

    # Fetch live URL (only called when fixture_path is None, after cache miss)
    try:
        resp = requests.get(FAECONOMY_URL, timeout=30)
        resp.raise_for_status()
        xml_content = resp.text
        log.info(f"news_cache: fetched {len(xml_content)} bytes from FAE")
    except Exception as e:
            # If live fetch fails, try to fall back to stale cache
            cached_events = _load_cache()
            if cached_events is not None:
                # Check if cache is stale (> 24 hours old) and warn loudly
                try:
                    if CACHE_FILE.exists():
                        data = json.loads(CACHE_FILE.read_text())
                        fetched_at = data.get("_fetched_at", 0)
                        hours_ago = (time.time() - fetched_at) / 3600.0
                        if hours_ago > 24:
                            log.warning("news_calendar: STALE CACHE — live fetch failed, using cache from %.1f hours ago", hours_ago)
                        else:
                            log.info("news_cache: live fetch failed, using recent cached %d events (%.1f hours old)", len(cached_events), hours_ago)
                    else:
                        log.info("news_cache: live fetch failed, using cached %d events", len(cached_events))
                except Exception:
                    log.info("news_cache: live fetch failed, using cached %d events", len(cached_events))
                # Loud failure mode: if ALLOW_STALE_NEWS_CACHE is not set to 1, raise
                if os.environ.get("ALLOW_STALE_NEWS_CACHE", "0") != "1":
                    raise RuntimeError(
                        f"news_calendar: live fetch failed ({e}); stale cache rejected (set ALLOW_STALE_NEWS_CACHE=1 to allow)."
                    ) from e
                return cached_events
            log.warning(f"news_cache: failed to fetch calendar: {e}")
            # Loud failure mode: no cache available and fetch failed
            if os.environ.get("ALLOW_STALE_NEWS_CACHE", "0") != "1":
                raise RuntimeError(
                    f"news_calendar: live fetch failed ({e}); no cache available (set ALLOW_STALE_NEWS_CACHE=1 to allow stale)."
                ) from e
            return []

    events = _parse_calendar_xml(xml_content)

    # Cache the result
    _save_cache(events)

    return events


def _extract_tag_text(block: str, tag: str) -> str | None:
    """Extract text from a tag with optional CDATA wrapper."""
    # Try with CDATA first
    m_cdata = re.search(rf"<{tag}><!\[CDATA\[([^\]]*)\]\]></{tag}>", block)
    if m_cdata:
        return m_cdata.group(1).strip()
    # Try without CDATA
    m_plain = re.search(rf"<{tag}>([^<]*)</{tag}>", block)
    if m_plain:
        return m_plain.group(1).strip()
    return None


def _parse_calendar_xml(xml_content: str) -> list[dict]:
    """Parse the Forex Factory XML calendar into a list of event dicts."""
    events: list[dict] = []
    event_blocks = re.findall(r"<event\b[^>]*>(.*?)</event>", xml_content, re.DOTALL)

    for block in event_blocks:
        try:
            title = _extract_tag_text(block, "title")
            country = _extract_tag_text(block, "country")
            date_str = _extract_tag_text(block, "date")
            time_str = _extract_tag_text(block, "time")
            impact = _extract_tag_text(block, "impact")

            if not all([title, country, date_str, time_str, impact]):
                continue

            # Parse date from MM-DD-YYYY
            try:
                event_date = datetime.strptime(date_str, "%m-%d-%Y").date()
            except ValueError:
                log.warning(f"news_cache: unparseable date: {date_str}")
                continue

            events.append({
                "title": title,
                "country": country,
                "date": event_date,
                "time": time_str,
                "impact": impact,
            })
        except Exception as e:
            log.warning(f"news_cache: failed to parse event block: {e}")
            continue

    return events


def is_news_blackout(timestamp: datetime, buffer_minutes: int = 5) -> tuple[bool, str]:
    """Check if a timestamp falls within ±buffer_minutes of a High-impact USD event.

    Returns:
        (True, reason) if a High-impact USD event is within the window
        (False, "") otherwise
    """
    # Fetch the weekly calendar (uses cache if available)
    events = fetch_weekly_calendar()

    # Convert the timestamp to ET for comparison
    ET_ZONE = ZoneInfo("America/New_York")
    if timestamp.tzinfo is None:
        timestamp_et = timestamp.replace(tzinfo=ET_ZONE)
    else:
        timestamp_et = timestamp.astimezone(ET_ZONE)

    # Also prepare UTC version for any downstream use
    timestamp_utc = timestamp_et.astimezone(UTC)

    for event in events:
        # Only consider High-impact USD events
        if event.get("country") != "USD" or event.get("impact") != "High":
            continue

        # Parse the event date+time in ET
        # Date is in MM-DD-YYYY format from the XML
        try:
            event_date = event["date"]  # Already a date object from parsing
            # Parse time like "2:00pm", "8:30am", "4:30am"
            time_match = re.match(r"(\d+):(\d+)(am|pm)", event["time"], re.IGNORECASE)
            if not time_match:
                log.warning(f"news_cache: unparseable event time: {event['time']}")
                continue

            hour = int(time_match.group(1))
            minute = int(time_match.group(2).strip())
            period = time_match.group(3).lower()

            # Convert to 24-hour
            if period == "am":
                if hour == 12:
                    hour_24 = 0
                else:
                    hour_24 = hour
            else:  # pm
                if hour == 12:
                    hour_24 = 12
                else:
                    hour_24 = hour + 12

            event_dt = datetime(event_date.year, event_date.month, event_date.day, hour_24, minute)

            # Make it timezone-aware in ET
            event_dt = event_dt.replace(tzinfo=ET_ZONE)

            # Compute time delta
            delta = abs((event_dt - timestamp_et).total_seconds()) / 60.0  # minutes

            if delta <= buffer_minutes:
                reason = f"{event['title']} ({event['impact']} impact, {event['country']})"
                return True, reason
        except Exception as e:
            log.warning(f"news_cache: error checking event blackout: {e}")
            continue

    return False, ""