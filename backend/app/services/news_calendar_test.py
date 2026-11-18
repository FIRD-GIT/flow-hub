import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent.parent))

import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from app.services.news_calendar import is_news_blackout, fetch_weekly_calendar

FIXTURE_PATH = str(Path(__file__).resolve().parent / "fixtures" / "news_fixture.xml")


def test_news_blackout_from_fixture():
    ET_ZONE = ZoneInfo("America/New_York")

    # Load fixture events directly (bypass live URL fetch due to SSL in test env)
    events = fetch_weekly_calendar(fixture_path=FIXTURE_PATH)
    assert len(events) >= 1, f"Fixture should load at least 1 event, got {len(events)}"

    # The fixture has FOMC at 09-22-2026 14:00 ET (2:00pm), GBP at 09-22-2026 04:30 ET (4:30am)
    fomc_time = datetime(2026, 9, 22, 14, 0, 0, tzinfo=ET_ZONE)

    # 3 minutes before FOMC -> blackout (True, reason contains FOMC)
    three_min_before = datetime(2026, 9, 22, 13, 57, 0, tzinfo=ET_ZONE)
    # Monkey-patch to use fixture events for blackout check
    import app.services.news_calendar as nc
    original_fetch = nc.fetch_weekly_calendar
    nc.fetch_weekly_calendar = lambda fixture_path=None: events
    try:
        blackout, reason = is_news_blackout(three_min_before)
        assert blackout is True, f"Expected blackout at 3 min before FOMC, got blackout={blackout}, reason={reason!r}"
        assert "FOMC" in reason, f"Expected 'FOMC' in reason, got: {reason!r}"
        print("PASS: 3 min before FOMC -> blackout=True")
    finally:
        nc.fetch_weekly_calendar = original_fetch

    # 30 minutes before FOMC -> NOT blackout (False, empty reason)
    thirty_min_before = datetime(2026, 9, 22, 13, 30, 0, tzinfo=ET_ZONE)
    blackout, reason = is_news_blackout(thirty_min_before)
    assert blackout is False, f"Expected NO blackout at 30 min before FOMC, got blackout={blackout}, reason={reason!r}"
    assert reason == "", f"Expected empty reason, got: {reason!r}"
    print("PASS: 30 min before FOMC -> blackout=False")

    # Non-USD event (GBP at 4:30am ET) -> NOT blackout
    bank_time = datetime(2026, 9, 22, 4, 30, 0, tzinfo=ET_ZONE)
    blackout, reason = is_news_blackout(bank_time)
    assert blackout is False, f"Expected NO blackout for GBP event, got blackout={blackout}, reason={reason!r}"
    assert reason == "", f"Expected empty reason for non-USD, got: {reason!r}"
    print("PASS: GBP High event -> blackout=False")

    # Verify fixture loaded correctly via module (without monkey-patch)
    fixture_events = fetch_weekly_calendar(fixture_path=FIXTURE_PATH)
    assert len(fixture_events) >= 1, f"Fixture should load events directly; got {len(fixture_events)}"
    titles = [e.get("title", "") for e in fixture_events]
    assert "FOMC Statement" in titles, f"Expected FOMC in fixture events, got titles: {titles}"
    print(f"PASS: Fixture loaded ({len(fixture_events)} events); FOMC found")

    print("All news calendar tests passed.")

if __name__ == "__main__":
    test_news_blackout_from_fixture()
