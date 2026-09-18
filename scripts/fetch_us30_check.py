#!/usr/bin/env python3
"""Verify US30 (YM=F) 15m data fetch via the existing Yahoo path."""
import asyncio
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND_ROOT))

from app.services import trading_bot  # noqa: E402


def main() -> int:
    df = asyncio.run(trading_bot.get_ohlc("US30", "15m"))
    if df is None or df.empty:
        print("RESULT: NO DATA")
        return 1
    print("bars:", len(df))
    print("start:", df.index[0])
    print("end:", df.index[-1])
    print("close min/max: {:.2f} / {:.2f}".format(df["close"].min(), df["close"].max()))
    print("last close: {:.2f}".format(df["close"].iloc[-1]))
    print("volume sum: {:.0f}".format(df["volume"].sum()))
    print("na rows:", int(df[["open", "high", "low", "close"]].isna().any(axis=1).sum()))
    print(df.tail(3).to_string())
    print("RESULT: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
