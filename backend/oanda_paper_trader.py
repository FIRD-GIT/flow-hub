#!/usr/bin/env python3
import argparse, csv, os, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import schedule
from zoneinfo import ZoneInfo

import oandapyV20
from oandapyV20 import API
from oandapyV20.endpoints import accounts, instruments, orders, positions
from oandapyV20.contrib.requests import MarketOrderRequest, StopLossDetails
from oandapyV20.contrib.requests.positionclose import PositionCloseRequest
from oandapyV20.exceptions import V20Error

import logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
    handlers=[
        logging.FileHandler('reports/oanda_paper_trader.log'),
        logging.StreamHandler()
    ]
)
log = logging.getLogger('c2')

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_c2_momentum import compute_signals, is_skip_session

ET = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")

TOKEN = os.environ.get("OANDA_TOKEN")
ACCOUNT_ID = os.environ.get("OANDA_ACCOUNT_ID")
if not TOKEN or not ACCOUNT_ID:
    log.error("ERROR: set OANDA_TOKEN and OANDA_ACCOUNT_ID env vars")
    sys.exit(1)

client = API(access_token=TOKEN, environment="practice")
ACCOUNT = ACCOUNT_ID
INSTRUMENT = "US30_USD"


def fetch_candles(end_dt=None, days=90):
    if end_dt is None:
        end_dt = datetime.now(UTC)
    if end_dt.tzinfo is None:
        end_dt = end_dt.replace(tzinfo=UTC)

    all_candles = []
    seen = set()
    # OANDA's `to` is exclusive and expects UTC. Convert ET -> UTC before formatting.
    to_param = end_dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000000000Z")

    for page in range(40):
        r = instruments.InstrumentsCandles(INSTRUMENT, params={
            "granularity": "M1", "price": "B",
            "count": 5000, "to": to_param,
        })
        resp = client.request(r)
        candles = resp.get("candles", [])
        if not candles:
            break
        new = [c for c in candles if c["time"] not in seen]
        if not new:
            break
        for c in new:
            seen.add(c["time"])
        all_candles.extend(new)
        # Paginate using the OLDEST bar in this batch (OANDA returns oldest-first).
        to_param = candles[0]["time"]

    if not all_candles:
        return pd.DataFrame()

    rows = []
    for c in all_candles:
        px = c.get("mid") or c.get("bid") or c.get("ask")
        rows.append({
            "datetime": c["time"],
            "open": float(px["o"]),
            "high": float(px["h"]),
            "low": float(px["l"]),
            "close": float(px["c"]),
            "volume": int(c.get("volume", 0)),
        })
    df = pd.DataFrame(rows)
    df["datetime"] = pd.to_datetime(df["datetime"])
    df = df.set_index("datetime").sort_index()
    df = df[~df.index.duplicated(keep="first")]
    return df


def get_nav():
    r = accounts.AccountSummary(accountID=ACCOUNT)
    resp = client.request(r)
    acct = resp.get("account", resp)
    return float(acct.get("balance", 0)) + float(acct.get("pl", 0))


def get_stop_distance(df):
    df_tz = df.tz_convert(ET) if df.index.tz is not None else df.tz_localize(UTC).tz_convert(ET)
    ranges = []
    for date in df_tz.index.normalize().unique()[-25:]:
        day = df_tz[df_tz.index.normalize() == date]
        mask = (day.index.map(lambda d: d.hour + d.minute / 60 >= 15.5) &
                (day.index.map(lambda d: d.hour + d.minute / 60 <= 16.0)))
        win = day[mask]
        if len(win) >= 2:
            ranges.append(win["high"].max() - win["low"].min())
    ranges = ranges[-20:]
    return float(np.median(ranges)) if ranges else 0.0


def place_order(units, stop_price):
    if os.environ.get("PAPER_EXECUTE", "false").strip().lower() != "true":
        raise RuntimeError("paper_execution_disabled")
    sl = StopLossDetails(price=stop_price)
    ordr = MarketOrderRequest(
        instrument=INSTRUMENT, units=units,
        stopLossOnFill=sl.data, timeInForce="FOK", positionFill="DEFAULT",
    )
    r = orders.OrderCreate(ACCOUNT, data=ordr.data)
    client.request(r)


def close_position(direction):
    if os.environ.get("PAPER_EXECUTE", "false").strip().lower() != "true":
        raise RuntimeError("paper_execution_disabled")
    if direction == "long":
        data = {"longUnits": "ALL"}
    else:
        data = {"shortUnits": "ALL"}
    r = positions.PositionClose(ACCOUNT, INSTRUMENT, data=data)
    client.request(r)


def run_signal(date_str=None, dry_run=False):
    log.info("signal check fired")
    if date_str:
        now_et = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=ET)
    else:
        now_et = datetime.now(UTC).astimezone(ET)
    if now_et.weekday() >= 5 or is_skip_session(now_et.date()):
        return
    end_dt = now_et.replace(hour=16, minute=0, second=0, microsecond=0)
    df = fetch_candles(end_dt=end_dt)
    if len(df) < 1000:
        return
    signals = compute_signals(df)
    target = now_et.date() if not date_str else now_et.date()
    today_row = None
    for idx, row in signals.iterrows():
        if pd.Timestamp(idx).date() == target:
            today_row = row
            break
    if today_row is None:
        return
    z = today_row["z_score"]
    signal = today_row["signal"]
    if signal == "no_trade" or not np.isfinite(z):
        return
    stop_dist = get_stop_distance(df)
    if stop_dist <= 0:
        return
    entry_price = float(today_row["entry_price"])
    if signal == "long":
        stop_price = entry_price - stop_dist
        units = abs(round((get_nav() * 0.0025) / stop_dist))
    else:
        stop_price = entry_price + stop_dist
        units = abs(round((get_nav() * 0.0025) / stop_dist))
    nav = get_nav()
    max_units_by_notional = int(nav / entry_price)
    units = min(units, max_units_by_notional)
    if signal == "short":
        units = -units
    if dry_run:
        log.info("%s: %s z=%s entry=%s stop=%s units=%s",
                 date_str or now_et.date(), signal, z, f"{entry_price:.2f}",
                 f"{stop_price:.2f}", units)
        return
    place_order(units, stop_price)


def run_close(dry_run=False):
    now_et = datetime.now(UTC).astimezone(ET)
    if now_et.weekday() >= 5:
        return
    r = positions.PositionDetails(ACCOUNT, INSTRUMENT)
    resp = client.request(r)
    pos = resp.get("position", resp)
    long_u = int(pos.get("longUnits", 0))
    short_u = int(pos.get("shortUnits", 0))
    if long_u > 0 and not dry_run:
        close_position("long")
    elif short_u > 0 and not dry_run:
        close_position("short")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-date", default=None)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--instrument", default="US30_USD")
    args = parser.parse_args()
    if not args.dry_run and os.environ.get("PAPER_EXECUTE", "false").strip().lower() != "true":
        log.error("Paper execution is disabled; set PAPER_EXECUTE=true to enable the practice runner.")
        sys.exit(1)
    global INSTRUMENT
    INSTRUMENT = args.instrument
    log.info("STARTUP: account=%s instrument=%s dry_run=%s et_now=%s",
             ACCOUNT_ID, INSTRUMENT, args.dry_run,
             datetime.now(UTC).astimezone(ET))

    if args.test_date:
        run_signal(date_str=args.test_date, dry_run=args.dry_run)
        return

    schedule.every().hour.do(lambda: log.info("heartbeat"))
    schedule.every().day.at("15:30:05").do(
        lambda: run_signal(dry_run=args.dry_run)
    )
    schedule.every().day.at("15:59:00").do(
        lambda: run_close(dry_run=args.dry_run)
    )
    while True:
        schedule.run_pending()
        import time
        time.sleep(1)


if __name__ == "__main__":
    main()
