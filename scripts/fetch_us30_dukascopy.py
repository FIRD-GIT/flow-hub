#!/usr/bin/env python3
"""Fetch US30 (Dow Jones) hourly data from Dukascopy and save to CSV."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

import dukascopy_python
from dukascopy_python.instruments import INSTRUMENT_IDX_AMERICA_E_D_J_IND

instrument = INSTRUMENT_IDX_AMERICA_E_D_J_IND
start_date = datetime(2013, 1, 1)
end_date = datetime.now()
interval = dukascopy_python.INTERVAL_HOUR_1

print(f"Fetching US30 (Dow Jones) from {start_date.date()} to {end_date.date()} (1h intervals)...")
print("This may take several minutes...")

df = dukascopy_python.fetch(
    instrument=instrument,
    interval=interval,
    offer_side=dukascopy_python.OFFER_SIDE_BID,
    start=start_date,
    end=end_date,
)

output_dir = Path(__file__).resolve().parents[1] / "data" / "dukascopy"
output_dir.mkdir(parents=True, exist_ok=True)
filename = output_dir / "US30_1h.csv"

if not df.empty:
    df.to_csv(filename)
    print(f"Saved to {filename}")
    print(f"Shape: {df.shape}")
    print(f"Date range: {df.index.min()} to {df.index.max()}")
    print(f"Columns: {list(df.columns)}")
else:
    print("No data returned.")
