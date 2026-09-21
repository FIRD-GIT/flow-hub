# NAS100 Minute Data Acquisition Strategy

## Problem
No minute-level NAS100 (NASDAQ 100 index) data available. Required for C2 validation.

## Sources to Try (in priority order)

### 1. Dukascopy Node (PRIORITY — already working for US30)
Instrument ID unknown. Try these in order:
```bash
# Via Dukascopy Node CLI (same method that worked for US30):
npx --yes dukascopy-node -i nas100idxusd -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i nasdaq100idxusd -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i ndxusd -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i ndxxusd -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i nas100 -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i nasdaq100 -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i index_nasdaq_100 -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
npx --yes dukascopy-node -i ndx -from 2021-01-01 -to 2026-09-19 -t m1 -f csv -dir data/dukascopy -bs 1 -bp 2000 -ch
```

### 2. Yahoo Finance via yfinance (Python)
Script: `backend/download_nas100.py`
- Tries `^NDX` in 8-day chunks over 2-year range
- Limitation: yfinance minute data limited to 8-day chunks
- Will require ~92 chunks (730 days / 8), ~2.3 minutes per chunk + sleep = ~35 minutes total

### 3. HistData (Python)
- Previously attempted: API fails (token/anti-scraping protection)
- Not recommended unless API changes

### 4. Alternative: Stooq
- Free historical data: https://stooq.com/q/d/?s=^ndq.us&i=m
- Can be downloaded via curl/wget as CSV
- Check if available

### 5. Alternative: Alpha Vantage / Polygon.io
- API keys required
- Check if project has API keys configured (check .env files)

## Fallback: Use NDQ_1h.csv as interim
File: `data/research/NDQ_1h.csv` (1-hour bars, Oct 2023 - Sep 2026)
- INSUFFICIENT for C2 backtest (29-minute trade requires 1-min bars)
- May be used for preliminary benchmark analysis only
- NOT logged as C2 evidence

## Dukascopy instrument naming convention
US30 worked as: `usa30idxusd`
Pattern: lowercase ticker + "idxusd"
Likely NAS100 candidates: `nas100idxusd`, `ndxusd`, `ndxxusd`
