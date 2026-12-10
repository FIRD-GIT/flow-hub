"use client";

import { RefreshCw, SlidersHorizontal, TrendingUp, Play } from "lucide-react";
import { useTrading } from "@/hooks/useTrading";
import { SignalCard } from "@/components/trading/SignalCard";
import { Signal } from "@/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useEffect, useState } from "react";
import { usePageMeta } from "@/components/layout/AppShell";
import { TradingControlPanel } from "@/components/trading/TradingControlPanel";

export default function TradingPage() {
  const { signals, performance, backtestReport, loading, error, refetch, lastScanAt, runScan } = useTrading();
  const [symbolFilter, setSymbolFilter] = useState("all");
  const [directionFilter, setDirectionFilter] = useState("all");
  const [outcomeFilter, setOutcomeFilter] = useState("all");
  const [sortOrder, setSortOrder] = useState("newest");
  const [signalLimit, setSignalLimit] = useState(20);

  useEffect(() => {
    setSignalLimit(20);
  }, [symbolFilter, directionFilter, outcomeFilter, sortOrder]);

  const visibleSignals = [...signals]
    .filter((signal) => symbolFilter === "all" || signal.symbol === symbolFilter)
    .filter(
      (signal) =>
        directionFilter === "all" || signal.signal_type === directionFilter,
    )
    .filter((signal) => outcomeFilter === "all" || signal.outcome === outcomeFilter)
    .sort((a, b) => {
      if (sortOrder === "confidence") return b.confidence - a.confidence;
      const difference = new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime();
      return sortOrder === "oldest" ? -difference : difference;
    });

  const recentlyResolved = [...signals]
    .filter((signal) => ["won", "lost", "expired"].includes(signal.outcome))
    .sort(
      (a, b) =>
        new Date(b.timestamp).getTime() - new Date(a.timestamp).getTime(),
    )
    .slice(0, 5);

  usePageMeta({
    title: "Trading",
    actions: (
      <>
        <Button onClick={() => runScan()}>
          <RefreshCw className="w-4 h-4 mr-2" /> Scan
        </Button>
        <Button onClick={() => refetch()}>
          <RefreshCw className="w-4 h-4 mr-2" /> Refresh
        </Button>
      </>
    ),
  });
  return (
    <div className="space-y-6">

      {error && (
        <div className="mb-6 bg-flow-red/10 border border-flow-red/30 text-flow-red rounded-lg p-4">
          Could not load signals: {error}
        </div>
      )}

      <div
        data-testid="research-freeze-banner"
        className="mb-6 bg-yellow-500/10 border border-yellow-500/40 text-yellow-300 rounded-lg p-4 text-sm"
      >
        <p className="font-semibold">
          RESEARCH_ONLY — ATR breakout strategy research is paused.
        </p>
        <p className="mt-1 text-yellow-200/90">
          US30 ATR breakout is validated on extended data. Other reviewed
          strategies (Bot 1 SMC, Bot 2 trend breakout, HTF trend,
          opening-range breakout, volatility momentum, mean reversion) are
          REJECTED on extended-data validation. Signals on this page are
          PAPER_ONLY alerts for research audit — no live trading, no
          prop-firm evaluation, and no order placement is enabled.
        </p>
      </div>

      <TradingControlPanel />

      <section className="mb-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-5">
        <div className="flex items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-xl font-semibold text-flow-text">Signal performance</h2>
            <p className="text-body-md text-flow-muted mt-1">Signal lifecycle analytics only</p>
          </div>
          {performance && performance.resolved_signals < 30 && (
            <span className="text-flow-muted text-xs text-right max-w-xs">
              Early data: insufficient resolved signals for reliable strategy assessment.
            </span>
          )}
        </div>
        {loading && !performance ? (
          <p className="text-flow-muted text-sm">Loading summary…</p>
        ) : performance ? (
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4">
            <SummaryStat label="Total" value={performance.total_signals} />
            <SummaryStat label="Pending" value={performance.pending_signals} valueClass="text-yellow-300" />
            <SummaryStat label="Won" value={performance.won_signals} valueClass="text-flow-green" />
            <SummaryStat label="Lost" value={performance.lost_signals} valueClass="text-flow-red" />
            <SummaryStat label="Expired" value={performance.expired_signals} valueClass="text-flow-muted" />
            <SummaryStat label="Win rate" value={`${performance.win_rate_percent.toFixed(2)}%`} />
          </div>
        ) : (
          <p className="text-flow-muted text-sm">Performance summary unavailable.</p>
        )}
        {performance && (
          <div className="mt-4 flex flex-wrap justify-between gap-2 text-xs text-flow-muted">
            <span>{performance.note}</span>
            <span>
              {lastScanAt
                ? `Last signal scan: ${formatLocalTimestamp(lastScanAt)}`
                : "No signal scan has been recorded."}
            </span>
          </div>
        )}
      </section>

      {backtestReport && (
        <section className="mb-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-5">
          <div className="flex items-center justify-between gap-3 mb-4">
            <div>
              <h2 className="text-lg font-semibold">Backtest Result</h2>
              <p className="text-flow-muted text-xs mt-1">
                atr_breakout on US30 (1h) — Holdout segment
              </p>
            </div>
            <span
              className={`text-base font-bold px-4 py-1.5 rounded-lg ${
                backtestReport.status.startsWith("PASS")
                  ? "bg-green-500/20 text-green-400 border border-green-500/40"
                  : "bg-red-500/20 text-red-400 border border-red-500/40"
              }`}
            >
              {backtestReport.status}
            </span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 mb-4">
            <div className="bg-flow-bg/40 rounded-lg p-3 border border-flow-border/60">
              <p className="text-flow-muted text-xs uppercase tracking-wide">Holdout Trades</p>
              <p className="text-xl font-bold mt-1">{backtestReport.holdout_trades}</p>
            </div>
            <div className="bg-flow-bg/40 rounded-lg p-3 border border-flow-border/60">
              <p className="text-flow-muted text-xs uppercase tracking-wide">Net P&L</p>
              <p className={`text-xl font-bold mt-1 ${backtestReport.holdout_net_pnl >= 0 ? 'text-green-400' : 'text-red-400'}`}>
                ${backtestReport.holdout_net_pnl.toLocaleString(undefined, {maximumFractionDigits: 2})}
              </p>
            </div>
            <div className="bg-flow-bg/40 rounded-lg p-3 border border-flow-border/60">
              <p className="text-flow-muted text-xs uppercase tracking-wide">Profit Factor</p>
              <p className="text-xl font-bold mt-1">{backtestReport.holdout_profit_factor.toFixed(2)}</p>
            </div>
            <div className="bg-flow-bg/40 rounded-lg p-3 border border-flow-border/60">
              <p className="text-flow-muted text-xs uppercase tracking-wide">Max Drawdown</p>
              <p className="text-xl font-bold mt-1">{backtestReport.holdout_max_drawdown.toFixed(1)}%</p>
            </div>
          </div>
          {backtestReport.png_available && backtestReport.monte_carlo_png && (
            <div className="mt-2 border border-flow-border/60 rounded-lg overflow-hidden">
              <img
                src={backtestReport.monte_carlo_png}
                alt="Monte Carlo Equity Curve"
                className="w-full object-contain"
                onError={(e) => {
                  const target = e.target as HTMLImageElement;
                  target.style.display = 'none';
                }}
              />
              <p className="text-flow-muted text-xs px-3 py-2">Equity curve with Monte Carlo percentile bands (p5–p95)</p>
            </div>
          )}
        </section>
      )}

      <section className="mb-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
        <div className="flex items-center gap-2 mb-3">
          <SlidersHorizontal className="w-4 h-4 text-flow-navy-4" />
          <h2 className="text-sm font-semibold">Signal history</h2>
          <span className="text-flow-muted text-xs">
            Showing {Math.min(signalLimit, visibleSignals.length)} of {visibleSignals.length}
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <FilterSelect label="Symbol" value={symbolFilter} onChange={setSymbolFilter} options={[
            ["all", "All symbols"], ["BTCUSD", "BTCUSD"], ["ETHUSD", "ETHUSD"],
            ["XAUUSD", "XAUUSD"], ["EURUSD", "EURUSD"],
          ]} />
          <FilterSelect label="Direction" value={directionFilter} onChange={setDirectionFilter} options={[
            ["all", "All directions"], ["long", "Long"], ["short", "Short"],
          ]} />
          <FilterSelect label="Outcome" value={outcomeFilter} onChange={setOutcomeFilter} options={[
            ["all", "All outcomes"], ["pending", "Pending"], ["won", "Won"],
            ["lost", "Lost"], ["expired", "Expired"],
          ]} />
          <FilterSelect label="Sort" value={sortOrder} onChange={setSortOrder} options={[
            ["newest", "Newest"], ["oldest", "Oldest"], ["confidence", "Highest confidence"],
          ]} />
        </div>
      </section>

      <section className="mb-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-5">
        <div className="mb-4">
          <h2 className="text-lg font-semibold">Recently resolved</h2>
          <p className="text-flow-muted text-xs mt-1">
            Latest signal outcomes from the alerts-only lifecycle tracker
          </p>
        </div>
        {recentlyResolved.length === 0 ? (
          <p className="text-flow-muted text-sm">
            No resolved signals yet — outcomes will appear after later candles reach TP, SL, or expiry.
          </p>
        ) : (
          <div className="space-y-3">
            {recentlyResolved.map((signal) => (
              <ResolvedSignalRow key={signal.id} signal={signal} />
            ))}
          </div>
        )}
      </section>

      <div className="space-y-4">
        {loading ? (
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
            <p className="text-flow-muted">Loading signals…</p>
          </div>
        ) : signals.length === 0 ? (
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 text-center">
            <p className="text-flow-muted text-lg">No signals yet</p>
            <p className="text-flow-muted mt-2">
              The SMC scan runs every 15 minutes. New setups will appear here
              automatically, or use Refresh.
            </p>
          </div>
        ) : visibleSignals.length === 0 ? (
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 text-center">
            <p className="text-flow-muted text-lg">No signals match these filters</p>
            <p className="text-flow-muted mt-2">Try selecting All for each filter.</p>
          </div>
        ) : (
          visibleSignals.slice(0, signalLimit).map((s: Signal) => (
            <SignalCard
              key={s.id}
              symbol={s.symbol}
              signalType={s.signal_type}
              entry={s.entry}
              stopLoss={s.stop_loss}
              takeProfit={s.take_profit}
              confidence={s.confidence}
              timestamp={s.timestamp}
              outcome={s.outcome}
              smcReasons={s.smc_reasons}
            />
          ))
        )}
      </div>
      {!loading && signalLimit < visibleSignals.length && (
        <div className="flex justify-center">
          <Button
            variant="secondary"
            onClick={() => setSignalLimit((current) => current + 20)}
          >
            Show 20 more signals
          </Button>
        </div>
      )}
    </div>
  );
}

function FilterSelect({
  label,
  value,
  onChange,
  options,
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  options: [string, string][];
}) {
  return (
    <label className="text-xs text-flow-muted">
      <span className="block mb-1 uppercase tracking-wide">{label}</span>
      <select
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="w-full rounded-lg border border-flow-border/60 bg-flow-bg/60 px-3 py-2 text-sm text-flow-text outline-none focus:border-flow-navy-3 focus:ring-1 focus:ring-flow-navy-3/30"
      >
        {options.map(([optionValue, optionLabel]) => (
          <option key={optionValue} value={optionValue}>{optionLabel}</option>
        ))}
      </select>
    </label>
  );
}

function ResolvedSignalRow({ signal }: { signal: Signal }) {
  const outcomeVariant: Record<
    Signal["outcome"],
    "green" | "yellow" | "red" | "gray"
  > = {
    pending: "yellow",
    won: "green",
    lost: "red",
    expired: "gray",
    cancelled: "gray",
  };

  return (
    <div className="rounded-lg border border-flow-border/60 bg-flow-bg/40 p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <span className="font-semibold">{signal.symbol}</span>
          <Badge variant={signal.signal_type === "long" ? "green" : "red"}>
            {signal.signal_type.toUpperCase()}
          </Badge>
          <Badge variant={outcomeVariant[signal.outcome]}>
            {signal.outcome}
          </Badge>
        </div>
        <span className="text-flow-muted text-xs">
          {formatLocalTimestamp(signal.timestamp)}
        </span>
      </div>
      <div className="grid grid-cols-3 gap-3 mt-3 text-xs">
        <div>
          <span className="text-flow-muted">Entry</span>
          <p className="font-mono mt-1">{formatPrice(signal.entry)}</p>
        </div>
        <div>
          <span className="text-flow-muted">Stop Loss</span>
          <p className="font-mono text-flow-red mt-1">{formatPrice(signal.stop_loss)}</p>
        </div>
        <div>
          <span className="text-flow-muted">Take Profit</span>
          <p className="font-mono text-flow-green mt-1">{formatPrice(signal.take_profit)}</p>
        </div>
      </div>
      <p className="text-flow-muted text-xs mt-3">
        Rationale: {signal.smc_reasons || "No rationale recorded."}
      </p>
      <p className="text-[11px] text-flow-muted mt-2">Alerts only — not financial advice.</p>
    </div>
  );
}

function formatLocalTimestamp(timestamp: string) {
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime())
    ? timestamp
    : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}

function formatPrice(value: number) {
  return `$${value.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  })}`;
}

function SummaryStat({
  label,
  value,
  valueClass = "text-flow-text",
}: {
  label: string;
  value: number | string;
  valueClass?: string;
}) {
  return (
    <div>
      <p className="text-flow-muted text-xs uppercase tracking-wide">{label}</p>
      <p className={`text-xl font-semibold mt-1 ${valueClass}`}>{value}</p>
    </div>
  );
}