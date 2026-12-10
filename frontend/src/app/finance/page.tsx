"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { RefreshCw, TrendingUp } from "lucide-react";
import { usePageMeta } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/Button";
import { api } from "@/lib/api";

type PortfolioSummary = {
  total_trades: number;
  closed_trades: number;
  wins: number;
  losses: number;
  breakeven: number;
  win_rate_percent: number;
  total_pnl_usd: number;
  avg_pnl_percent: number;
  total_signals: number;
  pending_signals: number;
  risk_per_trade_percent: number;
  max_total_risk_percent: number;
};

export default function FinancePage() {
  const [summary, setSummary] = useState<PortfolioSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  usePageMeta({ title: "Paper Portfolio" });

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await api.get<PortfolioSummary>("/api/portfolio/summary");
      setSummary(response.data);
    } catch (requestError) {
      setError(
        requestError instanceof Error
          ? requestError.message
          : "Portfolio summary could not be loaded.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <TrendingUp className="h-7 w-7 text-flow-navy-4" aria-hidden="true" />
            <h2 className="text-display-lg text-flow-text">Paper portfolio</h2>
          </div>
          <p className="mt-2 text-flow-muted">
            Recorded trade and signal outcomes from the backend ledger.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => void refresh()}
          disabled={loading}
        >
          <RefreshCw
            className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          {loading ? "Refreshing…" : "Refresh"}
        </Button>
      </header>

      <p className="rounded-lg border border-flow-yellow/30 bg-flow-yellow/10 p-4 text-sm text-flow-yellow">
        Paper and historical reporting only. No live orders are enabled by this portfolio view.
      </p>

      {error && (
        <p role="alert" className="rounded-lg border border-flow-red/30 bg-flow-red/10 p-4 text-sm text-flow-red">
          Could not load portfolio: {error}
        </p>
      )}

      {loading && !summary ? (
        <p className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-6 text-sm text-flow-muted" role="status">
          Loading portfolio summary…
        </p>
      ) : summary ? (
        <>
          <section aria-label="Portfolio metrics" className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Metric label="Recorded trades" value={summary.total_trades} />
            <Metric label="Closed trades" value={summary.closed_trades} />
            <Metric label="Win rate" value={`${summary.win_rate_percent.toFixed(2)}%`} />
            <Metric
              label="Recorded P&L"
              value={formatCurrency(summary.total_pnl_usd)}
              tone={summary.total_pnl_usd >= 0 ? "text-flow-green" : "text-flow-red"}
            />
            <Metric label="Wins" value={summary.wins} tone="text-flow-green" />
            <Metric label="Losses" value={summary.losses} tone="text-flow-red" />
            <Metric label="Pending signals" value={summary.pending_signals} />
            <Metric label="Total signals" value={summary.total_signals} />
          </section>

          <section className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
            <h3 className="font-semibold">Configured risk guardrails</h3>
            <dl className="mt-3 grid gap-4 sm:grid-cols-2">
              <div>
                <dt className="text-xs uppercase tracking-wide text-flow-muted">Documented risk per trade</dt>
                <dd className="mt-1 text-lg font-semibold tabular-nums">{summary.risk_per_trade_percent}%</dd>
              </div>
              <div>
                <dt className="text-xs uppercase tracking-wide text-flow-muted">Maximum total risk</dt>
                <dd className="mt-1 text-lg font-semibold tabular-nums">{summary.max_total_risk_percent}%</dd>
              </div>
            </dl>
            <p className="mt-3 text-xs text-flow-muted">
              These are display/configuration values, not a guarantee of realized risk or execution outcomes.
            </p>
          </section>

          <Link
            href="/trading"
            className="inline-flex items-center rounded-lg border border-flow-border/70 px-4 py-2 text-sm font-medium text-flow-navy-4 hover:border-flow-navy-3/60 hover:text-flow-text focus-visible-ring"
          >
            Open macro controls & paper ledger
          </Link>
        </>
      ) : (
        <p className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-6 text-sm text-flow-muted">
          No portfolio summary is available yet.
        </p>
      )}
    </div>
  );
}

function Metric({
  label,
  value,
  tone = "text-flow-text",
}: {
  label: string;
  value: string | number;
  tone?: string;
}) {
  return (
    <div className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-4">
      <p className="text-xs uppercase tracking-wide text-flow-muted">{label}</p>
      <p className={`mt-2 text-xl font-semibold tabular-nums ${tone}`}>{value}</p>
    </div>
  );
}

function formatCurrency(value: number) {
  return new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  }).format(value);
}
