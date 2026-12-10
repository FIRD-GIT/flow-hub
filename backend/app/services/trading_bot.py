"""
Trading Bot Service
Uses Kraken public API for crypto (BTC/USD, ETH/USD) and Yahoo Finance for
NDQ, US30, XAU/USD, EUR/USD. Trading is alerts-only/paper-trading only: no
auto-execution, no wallet access, no orders.
"""

import asyncio
import json
import time
from typing import Optional, Dict, Any, List
from io import StringIO

import httpx
import yfinance as yf
import pandas as pd
import redis

from app.config import settings
from app.services.symbols import normalize_symbol
from app.utils.clock import naive_utcnow

# Kraken public API
KRAKEN_API_URL = "https://api.kraken.com/0/public"

# Supported Kraken pairs: BTC/USD, ETH/USD
KRAKEN_PAIRS = {
    "BTCUSD": "XBTUSD",  # Kraken uses XBT for Bitcoin
    "ETHUSD": "ETHUSD",
}

# Yahoo Finance symbols for XAU/USD, EUR/USD and US30
# Use canonical symbols NDQ, US30, XAUUSD (aliases are normalised upstream)
YF_SYMBOLS = {
    "NDQ": "^NDX",
    "US30": "^DJI",
    "XAUUSD": "GC=F",
    "BTCUSD": "BTC-USD",
    "ETHUSD": "ETH-USD",
    "EURUSD": "EURUSD=X",
    "DXY": "DX-Y.NYB",
}

# Rate limiting: minimum 1 second between Kraken requests
_last_kraken_request_time = 0.0
RATE_LIMIT_INTERVAL = 1.0  # seconds


# Kraken expects numeric intervals in minutes:
# 1, 5, 15, 30, 60, 240, 1440, 10080, 21600
_KRAKEN_INTERVAL_MAP = {
    "1m": "1",
    "5m": "5",
    "15m": "15",
    "30m": "30",
    "1h": "60",
    "4h": "240",
    "1d": "1440",
    "1w": "10080",
}


def _kraken_interval(timeframe: str) -> str:
    """Convert human-readable timeframe to Kraken's numeric interval."""
    return _KRAKEN_INTERVAL_MAP.get(timeframe, timeframe)


def _get_redis_client():
    """Get Redis client with error handling for connection issues."""
    try:
        r = redis.from_url(settings.REDIS_URL, decode_responses=True, socket_connect_timeout=2, socket_timeout=2)
        r.ping()  # Test connection
        return r
    except Exception:
        return None


redis_client = _get_redis_client()


async def _kraken_request(endpoint: str, params: Optional[Dict] = None, cache_key: Optional[str] = None, cache_ttl: int = 60) -> Optional[Dict[str, Any]]:
    """Make a Kraken API request with rate limiting, retries, and caching."""
    global _last_kraken_request_time

    # Check Redis cache first
    if cache_key and redis_client:
        try:
            cached = redis_client.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception:
            pass  # Fall through to API call

    # Enforce rate limit (1 request/sec)
    elapsed = time.time() - _last_kraken_request_time
    if elapsed < RATE_LIMIT_INTERVAL:
        await asyncio.sleep(RATE_LIMIT_INTERVAL - elapsed)

    # Retry with exponential backoff
    max_retries = 3
    for attempt in range(max_retries):
        try:
            _last_kraken_request_time = time.time()
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{KRAKEN_API_URL}/{endpoint}",
                    params=params,
                    timeout=10.0,
                )
                response.raise_for_status()
                data = response.json()

                # Cache the result
                if cache_key and data.get("error") == [] and redis_client:
                    try:
                        redis_client.setex(cache_key, cache_ttl, json.dumps(data))
                    except Exception:
                        pass  # Cache is optional

                return data
        except Exception as e:
            if attempt < max_retries - 1:
                await asyncio.sleep(2 ** attempt)  # Exponential backoff
            else:
                print(f"Kraken API error ({endpoint}): {e}")
                return None


async def get_kraken_ticker(symbol: str) -> Optional[Dict[str, Any]]:
    """Get ticker data from Kraken (cached for 15 seconds)"""
    kraken_pair = KRAKEN_PAIRS.get(symbol.upper())
    if not kraken_pair:
        return None
    cache_key = f"kraken:ticker:{kraken_pair}"
    return await _kraken_request("Ticker", {"pair": kraken_pair}, cache_key, cache_ttl=15)


async def get_kraken_ohlc(symbol: str, interval: int = 15) -> Optional[pd.DataFrame]:
    """
    Get OHLC candle data from Kraken.
    Interval: 15 (15 minutes), 60 (1 hour), 240 (4 hours)
    Cached for the scan interval duration.
    """
    kraken_pair = KRAKEN_PAIRS.get(symbol.upper())
    if not kraken_pair:
        return None

    cache_key = f"kraken:ohlc:{kraken_pair}:{interval}"
    cache_ttl = 60  # 1 minute for 15m candles

    data = await _kraken_request("OHLC", {"pair": kraken_pair, "interval": interval}, cache_key, cache_ttl)
    if not data or "result" not in data:
        return None

    pair_data = await _extract_kraken_result(data)
    if pair_data is None:
        return None

    # Parse OHLC data: [time, open, high, low, close, vwap, volume, count]
    df = pd.DataFrame(pair_data, columns=["time", "open", "high", "low", "close", "vwap", "volume", "count"])
    df["time"] = pd.to_datetime(df["time"], unit="s")
    df.set_index("time", inplace=True)
    return df


# For Yahoo Finance symbols (XAU/USD, EUR/USD)
async def _extract_kraken_result(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """
    Extract pair data from a Kraken response.

    Kraken normalizes pair keys in responses (e.g. XBTUSD -> XXBTZUSD),
    so we can't look up by the requested pair name. Instead, return the
    first entry that isn't a metadata key like 'last'.
    """
    if not data or "result" not in data:
        return None
    for key, value in data["result"].items():
        if key != "last":
            return value
    return None

def normalize_yahoo_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    """Normalize Yahoo OHLC output for the shared 15m backtest/scan path."""
    result = df.copy()
    if not isinstance(result.index, pd.DatetimeIndex):
        timestamp_column = next((column for column in result.columns if str(column).lower() in {"datetime", "date", "time"}), None)
        if timestamp_column is None:
            raise ValueError("Yahoo data must contain a timestamp column or DatetimeIndex")
        result[timestamp_column] = pd.to_datetime(result[timestamp_column], utc=True)
        result = result.set_index(timestamp_column)
    result.index = pd.to_datetime(result.index, utc=True).tz_localize(None)
    result.columns = [str(column).lower().replace(" ", "_") for column in result.columns]
    core = ["open", "high", "low", "close", "volume"]
    for column in core:
        if column not in result.columns:
            if column == "volume":
                result[column] = 0.0
            else:
                raise ValueError(f"Yahoo data missing {column} column")
        result[column] = pd.to_numeric(result[column], errors="coerce")
    return result.dropna(subset=["open", "high", "low", "close"]).sort_index()


async def get_yf_ohlc(symbol: str, timeframe: str = "15m", period: str = "30d") -> Optional[pd.DataFrame]:
    """
    Get OHLC candle data from Yahoo Finance for XAU/USD, EUR/USD.
    timeframe: '15m', '1h', '4h'
    period: '30d', '60d', '90d'
    """
    yf_symbol = YF_SYMBOLS.get(symbol.upper())
    if not yf_symbol:
        return None

    cache_key = f"yf:ohlc:{yf_symbol}:{timeframe}:{period}"

    # Check Redis cache first
    cached = None
    if redis_client:
        try:
            cached = redis_client.get(cache_key)
        except Exception:
            pass
    if cached:
        return normalize_yahoo_ohlc(pd.read_json(StringIO(cached)))

    try:
        ticker = yf.Ticker(yf_symbol)
        df = ticker.history(period=period, interval=timeframe)

        if df.empty:
            return None

        df = normalize_yahoo_ohlc(df.reset_index())
        # Cache the result
        if redis_client:
            try:
                redis_client.setex(cache_key, 60, df.to_json(date_format="iso"))
            except Exception:
                pass

        return df
    except Exception as e:
        print(f"Yahoo Finance error for {symbol}: {e}")
        return None


async def get_price(symbol: str) -> Optional[float]:
    """Get current price for a symbol (alerts-only, no trading)."""
    symbol = symbol.upper()

    # Crypto via Kraken
    if symbol in KRAKEN_PAIRS:
        ticker = await get_kraken_ticker(symbol)
        pair_data = await _extract_kraken_result(ticker)
        if pair_data:
            ask_price = float(pair_data.get("a", ["0"])[0])
            return ask_price

    # XAU/USD, EUR/USD via Yahoo Finance
    if symbol in YF_SYMBOLS:
        try:
            ticker = yf.Ticker(YF_SYMBOLS[symbol])
            # Use 5d period: futures like GC=F can have empty 1d data outside
            # trading hours, and 1m data is limited to the last few days anyway
            hist = ticker.history(period="5d", interval="15m")
            if not hist.empty:
                return float(hist["Close"].iloc[-1])
        except Exception as e:
            print(f"Yahoo Finance error for {symbol}: {e}")
            return None

    return None


async def get_prices(symbols: List[str]) -> Dict[str, float]:
    """Get current prices for multiple symbols."""
    prices = {}
    for symbol in symbols:
        price = await get_price(symbol)
        if price is not None:
            prices[symbol.upper()] = price
    return prices


async def get_ohlc(symbol: str, timeframe: str = "15m") -> Optional[pd.DataFrame]:
    """
    Get OHLC candle data for multi-timeframe analysis.
    - Crypto (BTCUSD, ETHUSD): Kraken OHLC (timeframe mapped to interval)
    - NDQ, US30, XAUUSD, EURUSD: Yahoo Finance
    """
    symbol = normalize_symbol(symbol)

    # Map timeframe to Kraken interval
    timeframe_map = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60, "4h": 240, "1d": 1440}
    kraken_interval = timeframe_map.get(timeframe, 15)

    # Crypto via Kraken
    if symbol in KRAKEN_PAIRS:
        return await get_kraken_ohlc(symbol, interval=kraken_interval)

    # XAUUSD, EURUSD, NDQ, US30 via Yahoo Finance
    # Yahoo caps intraday history: 15m -> 60d max, 1h/4h -> 730d max
    if symbol in YF_SYMBOLS:
        if timeframe == "1m":
            yf_period = "7d"
        else:
            yf_period = "60d" if timeframe in {"5m", "15m", "30m"} else "730d"
        return await get_yf_ohlc(symbol, timeframe=timeframe, period=yf_period)

    return None


def analyze_market_structure(df: pd.DataFrame) -> Dict[str, Any]:
    """Analyze market structure (HH/HL/LH/LL)."""
    if df is None or len(df) < 20:
        return {"trend": "unknown"}

    closes = df["close"].values
    highs = df["high"].values
    lows = df["low"].values

    # Find recent swing points
    swing_high_indices = []
    swing_low_indices = []

    for i in range(5, len(highs) - 5):
        if highs[i] == highs[i-5:i+6].max():
            swing_high_indices.append(i)
        if lows[i] == lows[i-5:i+6].min():
            swing_low_indices.append(i)

    trend = "ranging"
    if len(swing_high_indices) >= 2:
        # Check HH/HL for uptrend
        recent_highs = [highs[i] for i in swing_high_indices[-3:]]
        recent_lows = [lows[i] for i in swing_low_indices[-3:]]

        if len(recent_highs) >= 2:
            hh = recent_highs[-1] > recent_highs[-2]
            hl = recent_lows[-1] > recent_lows[-2] if len(recent_lows) >= 2 else False

            if hh and hl:
                trend = "uptrend"
            elif recent_highs[-1] < recent_highs[-2] and recent_lows[-1] < recent_lows[-2]:
                trend = "downtrend"

    return {
        "trend": trend,
        "last_high": float(highs[-1]),
        "last_low": float(lows[-1]),
        "last_close": float(closes[-1]),
    }


async def generate_signal(symbol: str) -> Optional[Dict[str, Any]]:
    """Generate SMC trading signal for a symbol (alerts-only)."""
    symbol = normalize_symbol(symbol)

    # Get multi-timeframe data
    df_4h = await get_ohlc(symbol, "4h")
    df_1h = await get_ohlc(symbol, "1h")
    df_15m = await get_ohlc(symbol, "15m")

    if df_4h is None or df_1h is None or df_15m is None:
        return None

    market = analyze_market_structure(df_4h)
    current_price = float(df_15m["close"].iloc[-1])

    signal = None
    if market["trend"] == "uptrend":
        signal = {
            "symbol": symbol,
            "signal_type": "long",
            "entry": current_price,
            "stop_loss": current_price * 0.995,
            "take_profit": current_price * 1.02,
            "confidence": 0.5,
            "smc_reasons": ["market_structure_uptrend"],
        }
    elif market["trend"] == "downtrend":
        signal = {
            "symbol": symbol,
            "signal_type": "short",
            "entry": current_price,
            "stop_loss": current_price * 1.005,
            "take_profit": current_price * 0.98,
            "confidence": 0.5,
            "smc_reasons": ["market_structure_downtrend"],
        }

    return {
        "symbol": symbol,
        "current_price": current_price,
        "market_structure": market,
        "signal": signal,
        "timestamp": naive_utcnow().isoformat(),
    }


async def get_market_chart(symbol: str, timeframe: str = "15m", period: str = "30d") -> Optional[List[Dict]]:
    """Get market chart data for a symbol (alerts-only)."""
    df = await get_ohlc(symbol, timeframe)
    if df is None:
        return None
    return df.reset_index().to_dict(orient="records")