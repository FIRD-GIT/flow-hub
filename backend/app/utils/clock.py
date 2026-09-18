"""UTC clock helpers.

FLOW Hub persists all DateTime columns as timezone-naive UTC wall time.
``datetime.utcnow()`` is deprecated (Python 3.12+); these helpers are the
single replacement so call sites stay consistent:

- :func:`utcnow` -- timezone-aware UTC "now", for new code that wants tz info.
- :func:`naive_utcnow` -- the same instant with ``tzinfo`` stripped, for
  interop with naive DB columns and Python-side comparisons against
  DB-loaded values (naive-vs-aware comparison raises ``TypeError``).
"""

from datetime import datetime, timezone

__all__ = ["utcnow", "naive_utcnow"]


def utcnow() -> datetime:
    """Return the current UTC time as a timezone-aware datetime."""
    return datetime.now(timezone.utc)


def naive_utcnow() -> datetime:
    """Return the current UTC time as a naive datetime (tzinfo stripped).

    Value-equivalent to the deprecated ``datetime.utcnow()`` but implemented
    with the non-deprecated ``datetime.now(timezone.utc)``.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)
