#!/usr/bin/env python3
"""Migrate legacy job applications from a CSV file into the `jobs` table.

This script is idempotent on (company, role) and supports a dry-run mode,
an explicit truncate mode, plus explicit CSV->model mappings so CSV files with
non-trivial schemas (e.g. the grad-applications-2027 tracker) can be imported
without inventing database columns.

It is intentionally defensive: it inspects the live `Job` model to decide which
CSV columns to import, so it will never write to a column that does not exist.

Usage examples (run from the project root, i.e. /Users/firdab/Desktop/flow-hub):

    python3 scripts/migrate_old_applications.py --dry-run
    python3 scripts/migrate_old_applications.py --dry-run --csv /path/to/file.csv
    python3 scripts/migrate_old_applications.py                 # safe re-run
    python3 scripts/migrate_old_applications.py --truncate      # wipe then import

    # Grad tracker CSV (no `source` column; statuses need translation):
    python3 scripts/migrate_old_applications.py \\
        --csv /Users/firdab/projects/grad-applications-2027/tracker/tracker.csv \\
        --default-source manual \\
        --dry-run
"""

from __future__ import annotations

import argparse
import csv
import logging
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Set, Tuple

# --- Make `app.*` importable when run as `python3 scripts/<file>.py` ----------
# The `app` package lives at <project>/backend/app, so the directory that must
# be on sys.path is <project>/backend, not the project root itself.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_ROOT = PROJECT_ROOT / "backend"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy.exc import SQLAlchemyError  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models.job import Job  # noqa: E402

# --- Configuration ------------------------------------------------------------

DEFAULT_CSV_PATH = PROJECT_ROOT / "tracker" / "tracker.csv"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s :: %(message)s"

# Columns on the Job model that we will treat as dates when present in the CSV.
DATE_COLUMNS: Set[str] = {"date_applied", "deadline", "next_action_at"}

# Columns on the Job model that are NOT NULL and have no Python/DB default.
# Rows missing these will be skipped (logged as invalid).
REQUIRED_MODEL_COLUMNS: Set[str] = {"company", "role", "source"}

# Status default mirrors the Job model's column default.
DEFAULT_STATUS = "saved"

# Values that represent "no data" coming out of spreadsheet exports (NaN etc.).
NULL_TOKENS: Set[str] = {"", "nan", "n/a", "na", "none", "null", "-", "unknown"}

# Sensible defaults for importing the grad-applications-2027 tracker schema.
# You can override / extend either with --column-map / --status-map / --notes-cols.
DEFAULT_COLUMN_MAP: Dict[str, str] = {
    "role_title": "role",
    "follow_up_date": "next_action_at",
}

DEFAULT_STATUS_MAP: Dict[str, str] = {
    "researching": "saved",
    "ready": "applied",
    "applying": "applied",
    "awaiting review": "applied",
    "submitted": "assessment",
    "interview": "interview",
    "offer": "offer",
    "rejected": "rejected",
    "withdrawn": "withdrawn",
}

# CSV columns with no home on the Job model that get folded into `notes`
# (labelled) so nothing is lost.
DEFAULT_NOTE_COLS: Tuple[str, ...] = (
    "track", "hybrid", "start_date", "degree_required",
    "graduation_year_required", "main_technologies", "sponsorship",
    "fit_score", "cv_version", "tailored_evidence", "missing_evidence",
    "why_this_fits", "application_status",
)


# --- Logging ------------------------------------------------------------------

def _configure_logging() -> None:
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT)
    # Quiet down noisy SQL echo if it ever gets enabled elsewhere.
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


log = logging.getLogger("migrate_old_applications")


# --- Helpers ------------------------------------------------------------------

def _job_model_columns() -> Set[str]:
    """Return the set of attribute names defined on the SQLAlchemy Job model."""
    return {c.name for c in Job.__table__.columns}


def _normalize_key(value: str) -> str:
    return (value or "").strip().lower()


def _clean_text(value: Any) -> str:
    """Return a stripped value, mapped to '' when it is a spreadsheet NULL token."""
    if value is None:
        return ""
    s = str(value).strip()
    return "" if s.lower() in NULL_TOKENS else s


def _coerce_date(raw: Any) -> Tuple[Optional[datetime], Optional[str]]:
    """Parse an ISO-8601-like string into a datetime.

    Returns (datetime_or_None, raw_text_or_None). If the value is empty/NULL,
    both are None. If it fails to parse, datetime is None and the raw text is
    returned so the caller can fold it into notes instead of silently dropping
    it (e.g. a deadline of "Rolling admissions").
    """
    s = _clean_text(raw)
    if not s:
        return None, None
    try:
        # `fromisoformat` handles 'YYYY-MM-DD' and 'YYYY-MM-DDTHH:MM:SS[.fff][Z]'.
        return datetime.fromisoformat(s.replace("Z", "+00:00")), None
    except ValueError:
        log.warning("Could not parse date value %r; storing NULL.", s)
        return None, s


def _row_to_job_kwargs(
    row: Dict[str, str],
    model_columns: Set[str],
    *,
    column_map: Dict[str, str],
    status_map: Dict[str, str],
    notes_cols: Tuple[str, ...],
    default_source: Optional[str],
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Translate one CSV row into kwargs for `Job(**kwargs)`.

    Returns (kwargs, error_reason). If error_reason is not None, the row should
    be skipped. Unknown CSV columns are ignored and reported once after the run.
    """
    # Lower-cased, cleaned view of the row for forgiving lookups.
    normalized: Dict[str, str] = {
        (k or "").strip().lower(): _clean_text(v)
        for k, v in row.items()
        if k is not None
    }

    kwargs: Dict[str, Any] = {}
    date_notes: list[str] = []

    for csv_col, value in normalized.items():
        job_col = column_map.get(csv_col, csv_col)
        if job_col not in model_columns:
            continue
        if job_col == "id":
            continue
        if job_col in DATE_COLUMNS:
            dt, bad = _coerce_date(value)
            if bad is not None:
                date_notes.append(f"{csv_col}: {bad}")
            kwargs[job_col] = dt
        else:
            kwargs[job_col] = value if value != "" else None

    # Status translation: map the CSV's status vocabulary onto the app's set.
    if kwargs.get("status"):
        st = str(kwargs["status"]).lower()
        kwargs["status"] = status_map.get(st, kwargs["status"])
    else:
        kwargs["status"] = DEFAULT_STATUS

    # `source` is required on the model but may be absent from the CSV.
    if not kwargs.get("source"):
        if default_source:
            kwargs["source"] = default_source

    # Fold labelled extra columns + unparseable dates into `notes`.
    notes_lines: list[str] = []
    if kwargs.get("notes"):
        notes_lines.append(str(kwargs["notes"]))
    for col in notes_cols:
        key = col.strip().lower()
        if key in {"notes", "source", "id"}:
            continue
        value = normalized.get(key)
        if value:
            notes_lines.append(f"{col.strip()}: {value}")
    notes_lines.extend(date_notes)
    if notes_lines:
        kwargs["notes"] = "\n".join(notes_lines)
    else:
        kwargs["notes"] = None

    # Required model columns must be present after all mapping/cleanup.
    for required in REQUIRED_MODEL_COLUMNS:
        v = kwargs.get(required)
        if v is None or (isinstance(v, str) and not v.strip()):
            return {}, f"missing required column {required!r}"

    return kwargs, None


def _existing_keys(session) -> Set[Tuple[str, str]]:
    rows = session.query(Job.company, Job.role).all()
    return {(_normalize_key(c), _normalize_key(r)) for c, r in rows}


def _iter_csv_rows(csv_path: Path) -> Iterable[Dict[str, str]]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            yield row


def _parse_pairs(values: Optional[list[str]]) -> Dict[str, str]:
    """Parse a list of 'k=v,k2=v2' strings into a dict."""
    out: Dict[str, str] = {}
    for group in values or []:
        for part in group.split(","):
            if "=" in part:
                k, _, v = part.partition("=")
                out[k.strip()] = v.strip()
    return out
# --- Core migration -----------------------------------------------------------

def run_migration(
    csv_path: Path,
    *,
    dry_run: bool,
    truncate: bool,
    column_map: Optional[Dict[str, str]] = None,
    status_map: Optional[Dict[str, str]] = None,
    notes_cols: Optional[Tuple[str, ...]] = None,
    default_source: Optional[str] = None,
) -> int:
    if not csv_path.exists():
        log.error("CSV file not found: %s", csv_path)
        return 1

    model_columns = _job_model_columns()
    log.info("Detected %d Job columns: %s", len(model_columns), sorted(model_columns))

    # Ensure the schema exists so the migration works on a fresh DB without
    # requiring the API server to have booted first (mirrors main.py lifespan).
    Base.metadata.create_all(bind=engine)

    column_map = {**DEFAULT_COLUMN_MAP, **(column_map or {})}
    status_map = {**DEFAULT_STATUS_MAP, **(status_map or {})}
    notes_cols = notes_cols if notes_cols is not None else DEFAULT_NOTE_COLS

    session = SessionLocal()
    counts = {
        "read": 0,
        "inserted": 0,
        "would_insert": 0,
        "skipped_duplicate": 0,
        "skipped_invalid": 0,
    }
    unknown_columns: Set[str] = set()

    try:
        if truncate and not dry_run:
            deleted = session.query(Job).delete(synchronize_session=False)
            session.commit()
            log.warning("Truncated jobs table: %d row(s) deleted.", deleted)
        elif truncate and dry_run:
            log.warning(
                "--truncate + --dry-run: no rows will be deleted; "
                "the report below is what would happen after a real truncate."
            )

        existing = _existing_keys(session)
        log.info("Existing (company, role) keys in DB: %d", len(existing))

        for raw_row in _iter_csv_rows(csv_path):
            counts["read"] += 1

            for k in raw_row.keys():
                if k is None:
                    continue
                norm = k.strip().lower()
                if (
                    norm
                    and norm not in model_columns
                    and norm not in column_map
                    and norm not in notes_cols
                    and norm != "id"
                ):
                    unknown_columns.add(norm)

            kwargs, err = _row_to_job_kwargs(
                raw_row,
                model_columns,
                column_map=column_map,
                status_map=status_map,
                notes_cols=notes_cols,
                default_source=default_source,
            )
            if err is not None:
                log.warning("Row %d skipped: %s", counts["read"], err)
                counts["skipped_invalid"] += 1
                continue

            key = (
                _normalize_key(kwargs["company"]),
                _normalize_key(kwargs["role"]),
            )
            if key in existing:
                counts["skipped_duplicate"] += 1
                continue

            if dry_run:
                counts["would_insert"] += 1
                log.info(
                    "[dry-run] would insert: company=%r role=%r status=%s",
                    kwargs["company"],
                    kwargs["role"],
                    kwargs.get("status"),
                )
                existing.add(key)
                continue

            session.add(Job(**kwargs))
            existing.add(key)
            counts["inserted"] += 1

        if dry_run:
            session.rollback()
            log.info("Dry-run complete. No changes committed.")
        else:
            session.commit()
            log.info("Migration committed.")

    except SQLAlchemyError as exc:
        session.rollback()
        log.exception("Database error during migration: %s", exc)
        return 1
    except Exception as exc:  # noqa: BLE001
        session.rollback()
        log.exception("Unexpected error during migration: %s", exc)
        return 1
    finally:
        session.close()

    if unknown_columns:
        log.warning(
            "Ignored %d unknown CSV column(s) (not present on Job model): %s",
            len(unknown_columns),
            sorted(unknown_columns),
        )

    log.info(
        "Summary :: read=%d inserted=%d would_insert=%d "
        "skipped_duplicate=%d skipped_invalid=%d dry_run=%s truncate=%s",
        counts["read"], counts["inserted"], counts["would_insert"],
        counts["skipped_duplicate"], counts["skipped_invalid"],
        dry_run, truncate,
    )
    return 0
# --- CLI ----------------------------------------------------------------------

def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Migrate legacy job applications from CSV into the `jobs` table. "
            "Idempotent on (company, role). Safe to re-run."
        ),
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help=f"Path to the CSV file (default: {DEFAULT_CSV_PATH})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help=(
            "Parse the CSV and report what would be inserted/skipped; "
            "no DB writes or commits."
        ),
    )
    parser.add_argument(
        "--truncate",
        action="store_true",
        help=(
            "Delete all existing Job rows before importing. "
            "Use with care. Combine with --dry-run to preview."
        ),
    )
    parser.add_argument(
        "--column-map",
        action="append",
        default=None,
        metavar="CSV_COL=JOB_COL",
        help=(
            "Map a CSV column to a Job column (repeatable, comma-separated). "
            "e.g. --column-map role_title=role"
        ),
    )
    parser.add_argument(
        "--status-map",
        action="append",
        default=None,
        metavar="CSV_VALUE=JOB_STATUS",
        help=(
            "Translate a CSV status value to a Job status (repeatable, "
            "comma-separated). e.g. --status-map Researching=saved"
        ),
    )
    parser.add_argument(
        "--notes-cols",
        default=None,
        metavar="COL1,COL2",
        help=(
            "CSV columns to fold into `notes` (labelled). Defaults to the "
            "grad-tracker set. Pass an empty string to disable."
        ),
    )
    parser.add_argument(
        "--default-source",
        default=None,
        metavar="SOURCE",
        help=(
            "Value for the required `source` column when the CSV has none "
            "(e.g. --default-source manual)."
        ),
    )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    _configure_logging()
    args = _build_parser().parse_args(argv)

    column_map = _parse_pairs(args.column_map)
    status_map = _parse_pairs(args.status_map)
    if args.notes_cols is not None:
        notes_cols = tuple(
            c.strip() for c in args.notes_cols.split(",") if c.strip()
        )
    else:
        notes_cols = None

    log.info(
        "Starting migration :: csv=%s dry_run=%s truncate=%s default_source=%s",
        args.csv, args.dry_run, args.truncate, args.default_source,
    )
    return run_migration(
        args.csv,
        dry_run=args.dry_run,
        truncate=args.truncate,
        column_map=column_map,
        status_map=status_map,
        notes_cols=notes_cols,
        default_source=args.default_source,
    )


if __name__ == "__main__":
    raise SystemExit(main())