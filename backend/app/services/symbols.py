"""Canonical research symbols for FLOW Hub.

The research and paper-signal scope is deliberately restricted to:
  NDQ    - Nasdaq Cash / Nasdaq-100 cash index
  US30   - Dow Jones Industrial Average cash index
  XAUUSD - Gold Spot / U.S. Dollar
  BTCUSD - Bitcoin / U.S. Dollar (trading-alert scope)
  ETHUSD - Ethereum / U.S. Dollar (trading-alert scope)
  EURUSD - Euro / U.S. Dollar (trading-alert scope)

``US100``, ``NASDAQ100``, ``NDX``, ``DJI``, ``DOW``, ``GOLD``, ``XAU``,
``BTC``, ``ETH``, ``EUR``, and similar labels are treated as aliases so
historical configs and reports remain readable, but canonical artefacts
always use the short form above.
"""
from __future__ import annotations

from typing import Dict, Tuple


CANONICAL_SYMBOLS: Tuple[str, ...] = ("NDQ", "US30", "XAUUSD", "BTCUSD", "ETHUSD", "EURUSD")

SYMBOL_ALIASES: Dict[str, str] = {
    # NDQ / Nasdaq-100
    "NDQ": "NDQ",
    "NAS100": "NDQ",
    "NASDAQ": "NDQ",
    "NASDAQ100": "NDQ",
    "US100": "NDQ",
    "US100CASH": "NDQ",
    "NDX": "NDQ",
    "NDXCASH": "NDQ",
    # US30 / Dow Jones
    "US30": "US30",
    "DJI": "US30",
    "DJIA": "US30",
    "DOW": "US30",
    "US30CASH": "US30",
    # XAUUSD / Gold
    "XAUUSD": "XAUUSD",
    "XAU": "XAUUSD",
    "GOLD": "XAUUSD",
    "GOLDSPOT": "XAUUSD",
    # BTCUSD / Bitcoin
    "BTCUSD": "BTCUSD",
    "BTC": "BTCUSD",
    "BITCOIN": "BTCUSD",
    "BTCUSDT": "BTCUSD",
    # ETHUSD / Ethereum
    "ETHUSD": "ETHUSD",
    "ETH": "ETHUSD",
    "ETHER": "ETHUSD",
    "ETHUSDT": "ETHUSD",
    # EURUSD / Euro
    "EURUSD": "EURUSD",
    "EUR": "EURUSD",
    "EURO": "EURUSD",
}

SYMBOL_LABELS: Dict[str, str] = {
    "NDQ": "NDQ (Nasdaq Cash)",
    "US30": "US30 (Dow Jones Cash)",
    "XAUUSD": "XAUUSD (Gold Spot / USD)",
    "BTCUSD": "BTCUSD (Bitcoin / USD)",
    "ETHUSD": "ETHUSD (Ethereum / USD)",
    "EURUSD": "EURUSD (Euro / USD)",
}


def normalize_symbol(symbol: str) -> str:
    """Normalize an input symbol to one of the six canonical instruments."""
    if not isinstance(symbol, str):
        raise ValueError("symbol must be a string")
    key = symbol.strip().upper().replace("-", "").replace("_", "").replace("/", "")
    if key not in SYMBOL_ALIASES:
        raise ValueError(
            f"Unsupported symbol {symbol!r}; allowed instruments are "
            f"NDQ, US30, XAUUSD, BTCUSD, ETHUSD, EURUSD"
        )
    return SYMBOL_ALIASES[key]


def canonical_symbols() -> Tuple[str, ...]:
    """Return the canonical instruments in stable display order."""
    return CANONICAL_SYMBOLS


def symbol_label(symbol: str) -> str:
    """Return a user-facing label for a canonical symbol."""
    normalized = normalize_symbol(symbol)
    return SYMBOL_LABELS[normalized]
