"""Canonical historical market data access for FLOW research.

Sources are public market-data feeds only. This module never connects to a
broker, never submits an order, and never mutates trading state. Yahoo Finance
is used as a portable fallback/provider for cash-index and gold-futures proxies
when a locally curated Dukascopy export is unavailable.
"""
from __future__ import annotations

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
import yfinance as yf

from app.services.symbols import canonical_symbols, normalize_symbol, symbol_label

logger = logging.getLogger("flow.research.data")

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_DIR = PROJECT_ROOT / "data" / "research"

# Canonical historical CSV locations. XAUUSD and US30 preserve the existing
# curated local archives; NDQ uses the canonical research path.
SYMBOL_FILES: Dict[str, Dict[str, Any]] = {
    "NDQ": {
        "path": DATA_DIR / "NDQ_1h.csv",
        "legacy_paths": (
            PROJECT_ROOT / "data" / "dukascopy" / "US100_1h.csv",
            PROJECT_ROOT / "data" / "dukascopy" / "NDQ_1h.csv",
        ),
        "yahoo_symbol": "^NDX",
        "granularity": "1h",
        "asset_class": "index_cash",
    },
    "US30": {
        "path": PROJECT_ROOT / "data" / "dukascopy" / "US30_1h.csv",
        "legacy_paths": (DATA_DIR / "US30_1h.csv",),
        "yahoo_symbol": "^DJI",
        "granularity": "1h",
        "asset_class": "index_cash",
    },
    "XAUUSD": {
        "path": PROJECT_ROOT / "data" / "hf_cache" / "XAUUSD_1m.csv",
        "legacy_paths": (DATA_DIR / "XAUUSD_1h.csv",),
        "yahoo_symbol": "GC=F",
        "granularity": "1m",
        "asset_class": "metal_spot_proxy",
    },
}

REQUIRED_COLUMNS = ["open", "high", "low", "close", "volume"]


def source_path(symbol: str) -> Path:
    """Return the preferred local path for a canonical symbol."""
    normalized = normalize_symbol(symbol)
    return SYMBOL_FILES[normalized]["path"]


def find_local_path(symbol: str) -> Optional[Path]:
    """Return the first existing canonical or legacy CSV for a symbol."""
    normalized = normalize_symbol(symbol)
    candidates = [SYMBOL_FILES[normalized]["path"], *SYMBOL_FILES[normalized]["legacy_paths"]]
    for path in candidates:
        if path.exists():
            return path
    return None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def data_status() -> Dict[str, Any]:
    """Return local data availability and provenance for all instruments."""
    output: Dict[str, Any] = {}
    for symbol in canonical_symbols():
        path = find_local_path(symbol)
        meta_path = path.with_suffix(".meta.json") if path else None
        meta = None
        if meta_path and meta_path.exists():
            try:
                meta = json.loads(meta_path.read_text())
            except Exception:
                meta = {"error": "unreadable_meta"}
        output[symbol] = {
            "label": symbol_label(symbol),
            "available": path is not None,
            "path": str(path) if path else None,
            "rows": None,
            "date_range": None,
            "meta": meta,
        }
        if path:
            try:
                frame = pd.read_csv(path)
                timestamp_column = next(
                    (column for column in ("timestamp", "datetime") if column in frame.columns),
                    frame.columns[0],
                )
                timestamps = pd.to_datetime(frame[timestamp_column], errors="coerce", utc=True).dropna()
                output[symbol]["rows"] = int(len(frame))
                output[symbol]["date_range"] = {
                    "start": timestamps.min().isoformat() if len(timestamps) else None,
                    "end": timestamps.max().isoformat() if len(timestamps) else None,
                }
            except Exception as exc:
                output[symbol]["read_error"] = str(exc)
    return output


def _clean_yahoo_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Normalize a Yahoo download frame to [timestamp, OHLCV]."""
    if frame is None or frame.empty:
        raise ValueError("Provider returned no usable rows")
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = [str(item[0]).lower() for item in frame.columns]
    else:
        frame.columns = [str(column).lower() for column in frame.columns]
    if "open" not in frame.columns:
        raise ValueError("Provider frame has no open column")
    frame = frame[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce").dropna()
    frame = frame[~frame.index.duplicated(keep="first")].sort_index()
    timestamps = pd.to_datetime(frame.index, utc=True)
    frame.index = timestamps.tz_convert("UTC").tz_localize(None)
    frame.index.name = "timestamp"
    frame["volume"] = frame["volume"].fillna(0.0)
    return frame


def fetch_yahoo_history(symbol: str, period: str = "730d", interval: str = "1h") -> pd.DataFrame:
    """Fetch public Yahoo history for a canonical symbol (research only)."""
    normalized = normalize_symbol(symbol)
    provider_symbol = SYMBOL_FILES[normalized]["yahoo_symbol"]
    raw = yf.download(
        provider_symbol,
        period=period,
        interval=interval,
        progress=False,
        auto_adjust=False,
        threads=False,
    )
    cleaned = _clean_yahoo_frame(raw)
    logger.info(
        "Fetched %s %s history from Yahoo %s: %s rows (%s -> %s)",
        normalized, interval, provider_symbol, len(cleaned),
        cleaned.index[0], cleaned.index[-1],
    )
    return cleaned


def save_history(
    symbol: str,
    frame: pd.DataFrame,
    provider: str,
    provider_symbol: str,
    period: str,
    interval: str,
) -> Dict[str, Any]:
    """Write canonical CSV and provenance metadata for a symbol."""
    normalized = normalize_symbol(symbol)
    path = SYMBOL_FILES[normalized]["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    output = frame.copy()
    output.index.name = "timestamp"
    output.to_csv(path, index=True)

    meta = {
        "symbol": normalized,
        "provider": provider,
        "provider_symbol": provider_symbol,
        "period": period,
        "interval": interval,
        "rows": int(len(output)),
        "start": output.index[0].isoformat(),
        "end": output.index[-1].isoformat(),
        "sha256": sha256_file(path),
        "downloaded_at": datetime.now(timezone.utc).isoformat(),
        "timezone": "UTC",
        "purpose": "offline_research_only",
        "asset_class": SYMBOL_FILES[normalized]["asset_class"],
        "proxy_warning": (
            "Yahoo XAUUSD uses COMEX gold futures (GC=F) as a spot proxy because "
            "public Yahoo does not expose XAU/USD spot under a stable symbol."
            if normalized == "XAUUSD"
            else None
        ),
    }
    meta_path = path.with_suffix(".meta.json")
    meta_path.write_text(json.dumps(meta, indent=2) + "\n")
    return meta


def fetch_and_save_history(
    symbol: str,
    provider: str = "yahoo",
    period: str = "730d",
    interval: str = "1h",
) -> Dict[str, Any]:
    """Fetch and persist history for one canonical instrument."""
    normalized = normalize_symbol(symbol)
    if provider != "yahoo":
        raise ValueError("Only the public Yahoo provider is implemented")
    frame = fetch_yahoo_history(normalized, period=period, interval=interval)
    return save_history(
        normalized,
        frame,
        provider=provider,
        provider_symbol=SYMBOL_FILES[normalized]["yahoo_symbol"],
        period=period,
        interval=interval,
    )




def load_history(
    symbol: str,
    timeframe: str = "1h",
    max_rows: Optional[int] = None,
) -> pd.DataFrame:
    """Load local canonical history and resample if necessary."""
    from app.services.research_time import parse_timeframe, resample_ohlcv

    normalized = normalize_symbol(symbol)
    path = find_local_path(normalized)
    if path is None:
        raise FileNotFoundError(
            f"No local history for {normalized}. Run the research data refresh first."
        )
    timestamp_column = (
        "timestamp" if "timestamp" in pd.read_csv(path, nrows=0).columns else "datetime"
    )
    frame = pd.read_csv(path, parse_dates=[timestamp_column], index_col=timestamp_column)
    frame = frame[REQUIRED_COLUMNS].apply(pd.to_numeric, errors="coerce").dropna()
    frame = frame.sort_index()
    frame = frame[~frame.index.duplicated(keep="first")]
    timestamps = pd.to_datetime(frame.index)
    if timestamps.tz is not None:
        frame.index = timestamps.tz_convert("UTC").tz_localize(None)
    frame.index.name = "timestamp"

    requested = parse_timeframe(timeframe)
    source_delta = (
        pd.Timedelta(minutes=1) if normalized == "XAUUSD" else pd.Timedelta(hours=1)
    )
    if requested < source_delta:
        native = "1m" if normalized == "XAUUSD" else "1h"
        raise ValueError(f"Cannot resample {normalized} native {native} data down to {timeframe}")
    if requested != source_delta:
        frame = resample_ohlcv(frame, requested)
    if max_rows is not None:
        if max_rows <= 0:
            raise ValueError("max_rows must be positive")
        frame = frame.tail(max_rows)
    return frame
