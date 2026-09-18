"""Discovery source allowlist loader.

FLOW Hub never fetches from arbitrary user-entered URLs. The only permitted
external job sources are:
  - Greenhouse job boards explicitly configured via the JSON allowlist file
    (backend/config/discovery_sources.json, overridable with
    DISCOVERY_SOURCES_FILE), and/or
  - the comma-separated GREENHOUSE_BOARDS environment variable.

Both are merged and deduplicated. Boards whose tokens are not configured are
simply not fetched; nothing is scraped that has not been explicitly permitted.
"""
import json
import logging
from pathlib import Path
from typing import List, Optional

from app.config import settings

logger = logging.getLogger("flow.discovery")

DEFAULT_SOURCES_FILE = Path(__file__).resolve().parent.parent / "config" / "discovery_sources.json"


def _read_allowlist_file(path: Path) -> List[str]:
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except FileNotFoundError:
        logger.info("Discovery allowlist file not found: %s", path)
        return []
    except json.JSONDecodeError as exc:
        logger.error("Invalid JSON in discovery allowlist file %s: %s", path, exc)
        return []

    boards = data.get("greenhouse_boards", [])
    if not isinstance(boards, list):
        logger.warning("greenhouse_boards in %s must be a list; ignoring file.", path)
        return []
    return [str(b).strip() for b in boards if str(b).strip()]


def configured_greenhouse_boards() -> List[str]:
    """Return the merged, deduplicated, order-stable list of permitted boards."""
    boards: List[str] = []

    override = getattr(settings, "DISCOVERY_SOURCES_FILE", "") or ""
    if override:
        path = Path(override).expanduser()
        boards.extend(_read_allowlist_file(path))
    else:
        boards.extend(_read_allowlist_file(DEFAULT_SOURCES_FILE))

    env_value = (getattr(settings, "GREENHOUSE_BOARDS", "") or "").strip()
    if env_value:
        boards.extend(b.strip() for b in env_value.split(",") if b.strip())

    seen, unique = set(), []
    for b in boards:
        if b.lower() not in seen:
            seen.add(b.lower())
            unique.append(b)
    return unique


def discovery_sources_status() -> dict:
    """Non-secret report of what is configured, for the /sources endpoint."""
    boards = configured_greenhouse_boards()
    return {
        "greenhouse_boards": boards,
        "greenhouse_count": len(boards),
        "allowlist_file": str(DEFAULT_SOURCES_FILE),
        "allowlist_override": override_path(),
    }


def override_path() -> Optional[str]:
    override = getattr(settings, "DISCOVERY_SOURCES_FILE", "") or ""
    return override or None
