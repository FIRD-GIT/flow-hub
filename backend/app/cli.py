#!/usr/bin/env python3
"""CLI for managing job applications.

Usage (from project root):
    python3 -m backend.app.cli jobs list
    python3 -m backend.app.cli jobs list --status applied
    python3 -m backend.app.cli jobs show --id 1
    python3 -m backend.app.cli jobs add --company "TestCo" --role "TestRole" --status "applied"
    python3 -m backend.app.cli jobs update-status --id 1 --status "interview"
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from typing import Optional

# backend/ must be on sys.path for `python3 -m backend.app.cli` to work
from pathlib import Path as _Path

_ROOT = _Path(__file__).resolve().parent.parent.parent
_BACKEND = _ROOT / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from app.database import SessionLocal  # noqa: E402
from app.models.job import Job  # noqa: E402


# ─── Helpers ────────────────────────────────────────────────────────────────

def _print_table(jobs):
    if not jobs:
        print("(no jobs found)")
        return
    w_id = max(2, max(len(str(j.id)) for j in jobs))
    w_company = max(7, max(len(j.company or "") for j in jobs))
    w_role = max(4, max(len(j.role or "") for j in jobs))
    w_status = max(6, max(len(j.status or "") for j in jobs))
    w_source = max(6, max(len(j.source or "") for j in jobs))

    header = (
        f"{'ID':>{w_id}}  {'COMPANY':<{w_company}}  {'ROLE':<{w_role}}  "
        f"{'STATUS':<{w_status}}  {'SOURCE':<{w_source}}"
    )
    sep = "-" * len(header)
    print(header)
    print(sep)
    for j in jobs:
        print(
            f"{j.id:>{w_id}}  {(j.company or ''):<{w_company}}  "
            f"{(j.role or ''):<{w_role}}  "
            f"{(j.status or ''):<{w_status}}  {(j.source or ''):<{w_source}}"
        )




# ─── Subcommand implementations ──────────────────────────────────────────────

def cmd_list(status):
    session = SessionLocal()
    try:
        q = session.query(Job)
        if status:
            q = q.filter(Job.status == status)
        jobs = q.order_by(Job.id.asc()).all()
        _print_table(jobs)
        return 0
    finally:
        session.close()


def cmd_show(job_id):
    session = SessionLocal()
    try:
        job = session.get(Job, job_id)
        if job is None:
            print(f"Error: job {job_id} not found.", file=sys.stderr)
            return 1
        fields = [
            ("id", job.id),
            ("company", job.company),
            ("role", job.role),
            ("status", job.status),
            ("source", job.source),
            ("date_applied", job.date_applied),
            ("notes", job.notes),
            ("url", job.url),
            ("job_url", job.job_url),
            ("salary", job.salary),
            ("location", job.location),
            ("interview_dates", job.interview_dates),
            ("deadline", job.deadline),
            ("next_action_at", job.next_action_at),
            ("created_at", job.created_at),
            ("updated_at", job.updated_at),
        ]
        for name, value in fields:
            print(f"  {name}: {value}")
        return 0
    finally:
        session.close()


def cmd_add(
    company, role, status,
    source=None, notes=None, url=None, job_url=None,
    salary=None, location=None, interview_dates=None,
    deadline=None, next_action_at=None,
):
    session = SessionLocal()
    try:
        job = Job(
            company=company,
            role=role,
            status=status,
            source=source if source is not None else "manual",
            notes=notes,
            url=url,
            job_url=job_url,
            salary=salary,
            location=location,
            interview_dates=interview_dates,
            deadline=deadline,
            next_action_at=next_action_at,
        )
        session.add(job)
        session.commit()
        print(f"Created job {job.id}: {job.company} / {job.role}")
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def cmd_update_status(job_id, status):
    session = SessionLocal()
    try:
        job = session.get(Job, job_id)
        if job is None:
            print(f"Error: job {job_id} not found.", file=sys.stderr)
            return 1
        job.status = status
        session.commit()
        print(f"Updated job {job_id} status to '{status}'")
        return 0
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ─── Argument parser ────────────────────────────────────────────────────────

def _build_parser():
    parser = argparse.ArgumentParser(
        prog="backend.app.cli",
        description="Manage job applications.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # Top-level "jobs" subcommand containing nested subcommands.
    jobs_p = sub.add_parser("jobs", help="Job application operations")
    jobs_sub = jobs_p.add_subparsers(dest="subcommand", required=True)

    # jobs list
    p_list = jobs_sub.add_parser("list", help="List all jobs")
    p_list.add_argument(
        "--status", help="Filter by status (e.g. applied, saved, interview)"
    )

    # jobs show
    p_show = jobs_sub.add_parser("show", help="Show a single job")
    p_show.add_argument("--id", type=int, required=True, help="Job ID")

    # jobs add
    p_add = jobs_sub.add_parser("add", help="Add a new job")
    p_add.add_argument("--company", required=True, help="Company name")
    p_add.add_argument("--role", required=True, help="Job role / title")
    p_add.add_argument(
        "--status", required=True, help='Job status (e.g. "applied", "saved")'
    )
    p_add.add_argument("--source", help="Application source (default: manual)")
    p_add.add_argument("--notes", help="Free-text notes")
    p_add.add_argument("--url", help="Job posting URL")
    p_add.add_argument("--job-url", dest="job_url", help="Job posting URL (alias)")
    p_add.add_argument("--salary", help="Salary range")
    p_add.add_argument("--location", help="Job location")
    p_add.add_argument("--interview-dates", help="Interview dates (free text)")
    p_add.add_argument(
        "--deadline", help="Application deadline (ISO format, e.g. 2025-03-15)"
    )
    p_add.add_argument(
        "--next-action-at",
        help="Next action date (ISO format, e.g. 2025-03-10)",
    )

    # jobs update-status
    p_us = jobs_sub.add_parser("update-status", help="Update a job's status")
    p_us.add_argument("--id", type=int, required=True, help="Job ID")
    p_us.add_argument("--status", required=True, help="New status")

    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command != "jobs":
            parser.print_help()
            return 2

        # Ensure the schema exists so the CLI works on a fresh DB without
        # requiring the API server to have been started first. This mirrors
        # main.py's lifespan startup (Base.metadata.create_all).
        from app.database import Base as _Base, engine as _engine
        _Base.metadata.create_all(bind=_engine)

        sub = args.subcommand
        if sub == "list":
            return cmd_list(getattr(args, "status", None))
        if sub == "show":
            return cmd_show(args.id)
        if sub == "add":
            deadline = None
            if getattr(args, "deadline", None):
                deadline = datetime.fromisoformat(args.deadline)
            next_action_at = None
            if getattr(args, "next_action_at", None):
                next_action_at = datetime.fromisoformat(args.next_action_at)
            return cmd_add(
                company=args.company, role=args.role, status=args.status,
                source=getattr(args, "source", None),
                notes=getattr(args, "notes", None),
                url=getattr(args, "url", None),
                job_url=getattr(args, "job_url", None),
                salary=getattr(args, "salary", None),
                location=getattr(args, "location", None),
                interview_dates=getattr(args, "interview_dates", None),
                deadline=deadline, next_action_at=next_action_at,
            )
        if sub == "update-status":
            return cmd_update_status(args.id, args.status)
        parser.print_help()
        return 2
    except SystemExit:
        raise
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())


