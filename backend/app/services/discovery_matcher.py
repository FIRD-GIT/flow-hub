"""Explainable keyword/location matching for harvested opportunities.

Configurable matching for:
  - target keywords: graduate, software, engineer, platform, devops, infrastructure
  - target location: London

The matcher produces a human-readable match_reason so the review inbox shows
*why* a posting was imported.
"""
import logging
import re
from typing import List, Tuple

from app.models.opportunity import DISCOVERY_MATCH_KEYWORDS, DISCOVERY_TARGET_LOCATION

logger = logging.getLogger("flow.discovery")

_WORD_RE = re.compile(r"[a-z0-9+#]+")


def _tokens(text: str) -> List[str]:
    return _WORD_RE.findall((text or "").lower())


def _contains_keyword(text: str, keyword: str) -> bool:
    """Whole-token containment (so 'software' does not match 'softwarehouse')."""
    return keyword.lower() in _tokens(text)


def match_opportunity(
    title: str,
    location: str = "",
    description: str = "",
    keywords: Tuple[str, ...] = DISCOVERY_MATCH_KEYWORDS,
    target_location: str = DISCOVERY_TARGET_LOCATION,
) -> Tuple[bool, str]:
    """Return (is_match, match_reason).

    A posting matches when its title hits at least one target keyword. The
    target location, when present, is reported but does not reject a strong
    title match (location strings vary wildly across boards); it is added to
    the reason so the reviewer can decide.
    """
    title = title or ""
    location = location or ""
    matched = [kw for kw in keywords if _contains_keyword(title, kw)]

    if not matched:
        return False, ""

    reasons = [f"title keyword: {kw}" for kw in matched]

    loc_lower = location.lower()
    if target_location.lower() in loc_lower:
        reasons.append(f"location: {target_location}")
    elif location.strip():
        reasons.append(f"location listed as: {location.strip()}")

    if description:
        extra = [kw for kw in keywords if kw not in matched and _contains_keyword(description, kw)]
        if extra:
            reasons.append(f"description mentions: {', '.join(extra)}")

    return True, "; ".join(reasons)
