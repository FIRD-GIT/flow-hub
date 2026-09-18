    def generate_signals(self, bars, start_idx=0):
        """Generate signals for all bars using VWAP continuation strategy."""
        ...
        client, error = self._get_market_data_client()
        if error:
            logger.warning(f"Market data client unavailable: {error}")
            return self._create_empty_response(symbol, timeframe, "No market data client available")

        signal = self._get_latest_signal(symbol, timeframe)
        if signal is None:
            return self._create_empty_response(symbol, timeframe,
                "No signal available for symbol/timeframe")

        return self._create_signal_response(symbol, timeframe, signal)