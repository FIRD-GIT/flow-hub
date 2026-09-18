#!/usr/bin/env python3
"""Fetch canonical public market history for FLOW research instruments.

Research/data-only utility. No broker connection, no order placement, and no
live execution. Sources are public Yahoo Finance endpoints; local provenance
is written beside each CSV as a .meta.json sidecar.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.research_data import (
    canonical_symbols,
    fetch_and_save_history,
    data_status,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "symbols",
        nargs="*",
        help="Symbols to refresh; defaults to all canonical instruments",
    )
    parser.add_argument("--period", default="730d", help="Yahoo period (default 730d)")
    parser.add_argument("--interval", default="1h", help="Yahoo interval (default 1h)")
    parser.add_argument("--status-only", action="store_true", help="Print status and exit")
    args = parser.parse_args()

    if args.status_only:
        print(json.dumps(data_status(), indent=2))
        return 0

    symbols = [symbol.upper() for symbol in (args.symbols or canonical_symbols())]
    results = []
    for symbol in symbols:
        try:
            meta = fetch_and_save_history(
                symbol,
                provider="yahoo",
                period=args.period,
                interval=args.interval,
            )
            print(json.dumps(meta, indent=2))
            results.append(meta)
        except Exception as exc:
            print(f"ERROR {symbol}: {exc}", file=sys.stderr)
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
