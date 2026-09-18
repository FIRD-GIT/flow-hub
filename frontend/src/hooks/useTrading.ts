import { useState, useEffect, useCallback } from "react";
import { Signal, TradingPerformanceSummary, BacktestReport } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function useTrading() {
  const [signals, setSignals] = useState<Signal[]>([]);
  const [performance, setPerformance] = useState<TradingPerformanceSummary | null>(null);
  const [backtestReport, setBacktestReport] = useState<BacktestReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastScanAt, setLastScanAt] = useState<string | null>(null);

  const fetchSignals = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [signalsResponse, performanceResponse, backtestResponse, scanStatusResponse] = await Promise.all([
        fetch(`${API_BASE}/api/trading/signals`),
        fetch(`${API_BASE}/api/trading/performance-summary`),
        fetch(`${API_BASE}/api/trading/backtest/latest-report/US30/atr_breakout`),
        fetch(`${API_BASE}/api/trading/scan-status`),
      ]);
      if (!signalsResponse.ok) throw new Error("Failed to fetch signals");
      if (!performanceResponse.ok) throw new Error("Failed to fetch performance summary");
      setSignals(await signalsResponse.json());
      setPerformance(await performanceResponse.json());
      if (backtestResponse.ok) {
        const data = await backtestResponse.json();
        const report = data.report?.results?.holdout || {};
        setBacktestReport({
          status: (data.report as any)?.meta?.status || (report?.n_trades >= 30 && report?.net_pnl > 0 && report?.profit_factor > 1.0 ? "PASS" : "FAIL"),
          holdout_trades: report?.n_trades || 0,
          holdout_net_pnl: report?.net_pnl || 0,
          holdout_profit_factor: report?.profit_factor || 0,
          holdout_max_drawdown: report?.max_drawdown_pct || 0,
          monte_carlo_png: data.monte_carlo_png,
          png_available: data.png_available,
        });
      }
      if (scanStatusResponse.ok) {
        const scanStatus = await scanStatusResponse.json();
        setLastScanAt(scanStatus.last_run_at);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchSignals();
  }, [fetchSignals]);

  const runScan = useCallback(async () => {
    setLoading(true);
    try {
      const response = await fetch(`${API_BASE}/api/trading/run`, {
        method: "POST",
      });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Failed to run scan");
      }
      const result = await response.json();
      // Refresh signals and status
      await fetchSignals();
      return result;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
      throw e;
    } finally {
      setLoading(false);
    }
  }, [fetchSignals]);

  return {
    signals,
    performance,
    backtestReport,
    loading,
    error,
    lastScanAt,
    refetch: fetchSignals,
    runScan,
  };
}