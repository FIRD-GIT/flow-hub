"""
Hugging Face historical data loader for FLOW Hub.

Loads extended OHLCV history from Hugging Face datasets (e.g. Pcitycrypto/xauusd),
caches locally, resamples to the requested timeframe, and normalizes column names
to match the pipeline convention (open, high, low, close, volume).

This fills the critical data gap identified in the Bot 1 vs Bot 2 report:
prior to this, XAU/US30 had only ~71 days of 15m data from Yahoo Finance.
This source provides 12+ years of XAU/USD 1m data (4.2M rows).

Usage:
    from app.services.hf_data_loader import load_hf_ohlc
    df = load_hf_ohlc("XAUUSD", timeframe="15m")
"""
import logging
import os
from pathlib import Path
from typing import Optional

import pandas as pd

logger = logging.getLogger("flow.data.hf")

# Registry of available HF datasets.
# Maps (symbol, timeframe_granularity) -> HF dataset path + file.
HF_SOURCES = {
    "XAUUSD": {
        "repo": "Pcitycrypto/xauusd",
        "file": "XAUUSD_1m.csv",
        "granularity": "1m",
    },
}

# Cache directory for downloaded raw data.
CACHE_DIR = Path(__file__).resolve().parents[3] / "data" / "hf_cache"

# Timeframe -> pandas resample rule.
TIMEFRAME_RULES = {
    "1m": "1min", "5m": "5min", "15m": "15min", "30m": "30min",
    "1h": "1h", "4h": "4h", "1d": "1d",
}


def _download_raw(symbol: str) -> Path:
    """Download raw CSV from HF and cache locally. Returns path to cached file."""
    meta = HF_SOURCES[symbol]
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_path = CACHE_DIR / meta["file"]

    if cache_path.exists():
        logger.info("Using cached HF data: %s", cache_path)
        return cache_path

    logger.info("Downloading %s from HF dataset %s ...", meta["file"], meta["repo"])
    url = f"hf://datasets/{meta['repo']}/{meta['file']}"
    df = pd.read_csv(url)
    df.to_csv(cache_path)
    logger.info("Cached to %s (%d rows)", cache_path, len(df))
    return cache_path


def _load_raw(symbol: str) -> pd.DataFrame:
    """Load raw 1m CSV, parse dates, normalize column names."""
    path = _download_raw(symbol)
    df = pd.read_csv(path)
    # MetaTrader-style column names: <open>, <high>, etc.
    rename = {c: c.strip("<>").lower() for c in df.columns}
    df = df.rename(columns=rename)
    # Parse datetime index.
    dt_col = "datetime" if "datetime" in df.columns else df.columns[0]
    df[dt_col] = pd.to_datetime(df[dt_col])
    df = df.set_index(dt_col)
    df.index.name = "datetime"
    # Normalize volume column name.
    if "tickvol" in df.columns:
        df = df.rename(columns={"tickvol": "volume"})
    # Ensure standard column order.
    keep = [c for c in ["open", "high", "low", "close", "volume"] if c in df.columns]
    df = df[keep]
    return df.sort_index()


def _resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Resample 1m OHLCV to a higher timeframe."""
    agg = {
        "open": "first",
        "high": "max",
        "low": "min",
        "close": "last",
    }
    if "volume" in df.columns:
        agg["volume"] = "sum"
    return df.resample(rule).agg(agg).dropna()


def load_hf_ohlc(symbol: str, timeframe: str = "15m") -> Optional[pd.DataFrame]:
    """Load extended history for a symbol and resample to `timeframe`.

    Args:
        symbol: Instrument symbol (e.g. "XAUUSD").
        timeframe: Target timeframe (1m, 5m, 15m, 30m, 1h, 4h, 1d).

    Returns:
        DataFrame with datetime index and columns [open, high, low, close, volume],
        or None if the symbol is not available.
    """
    symbol = symbol.upper()
    if symbol not in HF_SOURCES:
        logger.warning("No HF data source registered for %s", symbol)
        return None
    if timeframe not in TIMEFRAME_RULES:
        logger.warning("Unsupported timeframe %s; supported: %s",
                       timeframe, list(TIMEFRAME_RULES.keys()))
        return None

    raw = _load_raw(symbol)
    rule = TIMEFRAME_RULES[timeframe]
    if rule == "1min":
        return raw
    return _resample(raw, rule)


if __name__ == "__main__":
    # Quick demo.
    import sys
    tf = sys.argv[1] if len(sys.argv) > 1 else "15m"
    df = load_hf_ohlc("XAUUSD", tf)
    if df is not None:
        print(f"XAUUSD {tf}: {len(df)} bars, {df.index[0]} -> {df.index[-1]}")
        print(df.head(3))
