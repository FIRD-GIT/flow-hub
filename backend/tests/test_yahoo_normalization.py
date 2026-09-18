from datetime import datetime

import pandas as pd

from app.services.trading_bot import normalize_yahoo_ohlc


def test_normalize_yahoo_output_sets_sorted_datetime_index_and_numeric_ohlc():
    raw = pd.DataFrame({
        "Datetime": ["2026-01-01T00:30:00Z", "2026-01-01T00:15:00Z", "2026-01-01T00:45:00Z"],
        "Open": [101, "100", 102],
        "High": [102, 101, 103],
        "Low": [100, 99, 101],
        "Close": [101.5, 100.5, None],
        "Volume": [10, 9, 11],
    })
    result = normalize_yahoo_ohlc(raw)
    assert isinstance(result.index, pd.DatetimeIndex)
    assert result.index.is_monotonic_increasing
    assert len(result) == 2
    assert result.loc[datetime(2026, 1, 1, 0, 15), "open"] == 100
    assert result["close"].dtype.kind in "fc"