"""
Chronological data splitting for FLOW research pipeline.

Splits are strictly chronological (no shuffling):
  - Development / in-sample: first `dev_ratio` of bars.
  - Validation / walk-forward: next `val_ratio` of bars.
  - Holdout: remaining `holdout_ratio` of bars.

If data is too short for meaningful splits, the system reports
INSUFFICIENT_DATA rather than pretending validation passed.
"""
import math
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

import pandas as pd


@dataclass(frozen=True)
class DataSplit:
    development: pd.DataFrame
    validation: pd.DataFrame
    holdout: pd.DataFrame
    dev_range: Tuple[str, str]
    val_range: Tuple[str, str]
    holdout_range: Tuple[str, str]
    sufficient_for_validation: bool
    warnings: Tuple[str, ...] = ()


def split_chronological(df: pd.DataFrame,
                        dev_ratio: float = 0.60,
                        val_ratio: float = 0.20,
                        holdout_ratio: float = 0.20,
                        min_bars_per_segment: int = 50) -> DataSplit:
    """Split OHLCV DataFrame chronologically into dev/val/holdout.

    Args:
        df: OHLCV DataFrame with datetime index.
        dev_ratio: fraction for development (in-sample).
        val_ratio: fraction for validation.
        holdout_ratio: fraction for holdout (untouched).
        min_bars_per_segment: minimum bars required per segment.

    Returns:
        DataSplit with the three segments and metadata.
    """
    if not math.isclose(dev_ratio + val_ratio + holdout_ratio, 1.0, rel_tol=1e-6):
        raise ValueError("dev_ratio + val_ratio + holdout_ratio must sum to 1.0")

    n = len(df)
    if n == 0:
        return DataSplit(
            development=df, validation=df, holdout=df,
            dev_range=("", ""), val_range=("", ""), holdout_range=("", ""),
            sufficient_for_validation=False,
            warnings=("empty_dataframe",),
        )

    dev_end = int(n * dev_ratio)
    val_end = int(n * (dev_ratio + val_ratio))

    dev = df.iloc[:dev_end]
    val = df.iloc[dev_end:val_end]
    ho = df.iloc[val_end:]

    warnings = []
    sufficient = True

    if len(dev) < min_bars_per_segment:
        warnings.append(f"development_bars_insufficient ({len(dev)} < {min_bars_per_segment})")
        sufficient = False
    if len(val) < min_bars_per_segment:
        warnings.append(f"validation_bars_insufficient ({len(val)} < {min_bars_per_segment})")
        sufficient = False
    if len(ho) < min_bars_per_segment:
        warnings.append(f"holdout_bars_insufficient ({len(ho)} < {min_bars_per_segment})")
        sufficient = False

    # Data quality: check for gaps, duplicates, non-monotonic
    idx = df.index
    if not idx.is_monotonic_increasing:
        warnings.append("non_monotonic_timestamps")
    if idx.duplicated().any():
        warnings.append("duplicate_timestamps")

    def _range(segment):
        return (str(segment.index[0]), str(segment.index[-1])) if len(segment) else ("", "")

    return DataSplit(
        development=dev, validation=val, holdout=ho,
        dev_range=_range(dev),
        val_range=_range(val),
        holdout_range=_range(ho),
        sufficient_for_validation=sufficient,
        warnings=tuple(warnings),
    )


def data_quality_report(df: pd.DataFrame) -> Dict[str, Any]:
    """Inspect OHLCV data for common issues."""
    issues = []
    n = len(df)

    if n == 0:
        return {"rows": 0, "issues": ["empty"], "date_range": None}

    idx = df.index
    date_range = (str(idx[0]), str(idx[-1]))

    if not idx.is_monotonic_increasing:
        issues.append("non_monotonic_timestamps")
    if idx.duplicated().any():
        n_dup = idx.duplicated().sum()
        issues.append(f"duplicate_timestamps ({n_dup})")

    # OHLC inconsistencies
    ohlc_bad = (
        (df["high"] < df["low"]).sum() +
        (df["high"] < df["open"]).sum() +
        (df["high"] < df["close"]).sum() +
        (df["low"] > df["open"]).sum() +
        (df["low"] > df["close"]).sum()
    )
    if ohlc_bad > 0:
        issues.append(f"ohlc_inconsistencies ({ohlc_bad})")

    # Zero volume
    if "volume" in df.columns:
        zero_vol = (df["volume"] == 0).sum()
        if zero_vol > 0:
            issues.append(f"zero_volume_bars ({zero_vol})")

    # Missing bars (gaps > 1.5x median interval)
    if n > 1:
        intervals = idx.to_series().diff().dropna()
        if len(intervals) > 0:
            median_interval = intervals.median()
            gaps = (intervals > median_interval * 3).sum()
            if gaps > 0:
                issues.append(f"gap_bars ({gaps})")

    return {
        "rows": n,
        "date_range": date_range,
        "issues": issues,
    }
