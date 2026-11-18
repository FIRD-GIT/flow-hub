"""Legacy VWAP service placeholder retained for compatibility."""

import logging

logger = logging.getLogger("flow.vwap")


def generate_signals(self, bars, start_idx=0):
    """Generate signals for all bars using the legacy VWAP continuation path."""
    del bars, start_idx
    client, error = self._get_market_data_client()
    if error:
        logger.warning("Market data client unavailable: %s", error)
        return self._create_empty_response(
            self.symbol,
            self.timeframe,
            "No market data client available",
        )

    signal = self._get_latest_signal(self.symbol, self.timeframe)
    if signal is None:
        return self._create_empty_response(
            self.symbol,
            self.timeframe,
            "No signal available for symbol/timeframe",
        )

    return self._create_signal_response(self.symbol, self.timeframe, signal)