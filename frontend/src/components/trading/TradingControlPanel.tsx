"use client";

import {
  Activity,
  Bot,
  Clock3,
  LoaderCircle,
  MessageCircle,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { api } from "@/lib/api";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";

type MacroBrief = {
  id: number;
  symbol: string;
  bias: string;
  regime: string;
  status: string;
  summary: string;
  evidence: { items?: unknown[] } | null;
  missing_inputs: string[] | null;
  generated_at: string;
  valid_until: string;
  model: string | null;
  actionable: boolean;
};

type MacroContext = {
  source_status: {
    source: string;
    status: string;
    checked_at: string | null;
    succeeded_at: string | null;
    records_count: number;
    error_code: string | null;
  }[];
};

type SchedulerStatus = {
  running: boolean;
  native_breakout_enabled: boolean;
  jobs: { id: string; trigger: string; next_run_at: string | null }[];
  last_native_scan: {
    timestamp: string;
    success: boolean;
    details: {
      trigger?: string;
      status?: string;
      candle_timestamp?: string | null;
    } | null;
  } | null;
};

type PaperTrade = {
  id: number;
  strategy_name: string;
  symbol: string;
  side: string;
  requested_entry: number;
  actual_fill: number | null;
  requested_stop: number;
  requested_target: number | null;
  size: number;
  risk_pct: number | null;
  risk_amount: number | null;
  macro_bias: string | null;
  timeframe: string | null;
  source_setup: string | null;
  status: string;
  exit_price: number | null;
  exit_timestamp: string | null;
  exit_reason: string | null;
  net_pnl: number | null;
  created_at: string;
};

type PaperTradeList = {
  items: PaperTrade[];
  total: number;
};

type PaperPerformance = {
  mode: string;
  live_orders_enabled: boolean;
  open_trades: number;
  closed_trades: number;
  wins: number;
  losses: number;
  win_rate_percent: number;
  net_pnl: number;
  starting_balance: number;
  current_equity: number;
};

type RiskConfig = {
  risk_pct: number;
  starting_balance: number;
  max_daily_losses: number;
  updated_at: string | null;
};

type Feedback = { tone: "success" | "error"; message: string };
type TabId = "macro" | "scanner" | "ledger" | "risk";

const TABS: { id: TabId; label: string }[] = [
  { id: "macro", label: "Macro" },
  { id: "scanner", label: "Scanner & schedule" },
  { id: "ledger", label: "Paper ledger" },
  { id: "risk", label: "Risk & Telegram" },
];

export function TradingControlPanel() {
  const [activeTab, setActiveTab] = useState<TabId>("macro");
  const [controlToken, setControlToken] = useState("");
  const [macroContext, setMacroContext] = useState<MacroContext | null>(null);
  const [briefs, setBriefs] = useState<MacroBrief[]>([]);
  const [scheduler, setScheduler] = useState<SchedulerStatus | null>(null);
  const [paperTrades, setPaperTrades] = useState<PaperTradeList | null>(null);
  const [paperPerformance, setPaperPerformance] =
    useState<PaperPerformance | null>(null);
  const [riskConfig, setRiskConfig] = useState<RiskConfig | null>(null);
  const [riskPercent, setRiskPercent] = useState("");
  const [startingBalance, setStartingBalance] = useState("");
  const [maxDailyLosses, setMaxDailyLosses] = useState("");
  const [tradeStatus, setTradeStatus] = useState("open");
  const [closingTradeId, setClosingTradeId] = useState<number | null>(null);
  const [exitPrices, setExitPrices] = useState<Record<number, string>>({});
  const [loading, setLoading] = useState(true);
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [readError, setReadError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<Feedback | null>(null);

  const refreshReadOnly = useCallback(async () => {
    setLoading(true);
    setReadError(null);
    const results = await Promise.allSettled([
      api.get<MacroContext>("/api/trading/macro-context"),
      api.get<MacroBrief[]>("/api/trading/macro-briefs", {
        params: { symbol: "XAUUSD", limit: 20 },
      }),
      api.get<SchedulerStatus>("/api/trading/scheduler-status"),
      api.get<PaperTradeList>("/api/trading/paper-trades", {
        params: { status: tradeStatus, limit: 20 },
      }),
      api.get<PaperPerformance>("/api/trading/paper-trade"),
    ]);

    const failures: string[] = [];
    if (results[0].status === "fulfilled") setMacroContext(results[0].value.data);
    else failures.push("macro source status");
    if (results[1].status === "fulfilled") setBriefs(results[1].value.data);
    else failures.push("macro brief history");
    if (results[2].status === "fulfilled") setScheduler(results[2].value.data);
    else failures.push("scheduler status");
    if (results[3].status === "fulfilled") setPaperTrades(results[3].value.data);
    else failures.push("paper ledger");
    if (results[4].status === "fulfilled")
      setPaperPerformance(results[4].value.data);
    else failures.push("paper performance");

    setReadError(
      failures.length
        ? `Could not load ${failures.join(", ")}. Use Refresh to try again.`
        : null,
    );
    setLoading(false);
  }, [tradeStatus]);

  useEffect(() => {
    void refreshReadOnly();
  }, [refreshReadOnly]);

  const runAction = async <T,>(
    key: string,
    operation: () => Promise<T>,
    successMessage: (result: T) => string,
  ): Promise<T | null> => {
    setBusyAction(key);
    setFeedback(null);
    try {
      const result = await operation();
      setFeedback({ tone: "success", message: successMessage(result) });
      return result;
    } catch (error) {
      setFeedback({ tone: "error", message: apiErrorMessage(error) });
      return null;
    } finally {
      setBusyAction(null);
    }
  };

  const tokenHeaders = () => ({
    headers: { "X-Paper-Risk-Token": controlToken.trim() },
  });

  const refreshMacro = async () => {
    const result = await runAction(
      "macro",
      () =>
        api.post<{ brief_count: number; status: string }>(
          "/api/trading/macro-scan",
          undefined,
          tokenHeaders(),
        ),
      (data) =>
        data.data.brief_count
          ? `Macro refresh complete; ${data.data.brief_count} briefs generated.`
          : "Refresh completed, but no new briefs were created. Check source/model status.",
    );
    if (result) await refreshReadOnly();
  };

  const runBreakoutScan = async () => {
    if (
      !window.confirm(
        "Check the latest closed XAUUSD candle? A qualifying macro-aligned setup may create a paper ledger entry and send a Telegram alert.",
      )
    )
      return;
    const result = await runAction(
      "scanner",
      () =>
        api.post<{ status: string }>("/api/trading/native-breakout/run", undefined, tokenHeaders()),
      (data) => `Manual breakout check: ${data.data.status.replaceAll("_", " ")}.`,
    );
    if (result) await refreshReadOnly();
  };

  const syncPaperTrades = async () => {
    if (
      !window.confirm(
        "Sync open paper trades against newer candles? Reached stops or targets will close ledger entries.",
      )
    )
      return;
    const result = await runAction(
      "sync",
      () =>
        api.post<{ open_checked: number; closed: number }>(
          "/api/trading/paper-trades/sync",
          undefined,
          tokenHeaders(),
        ),
      (data) =>
        `Checked ${data.data.open_checked} open trades; ${data.data.closed} closed from stop/target candles.`,
    );
    if (result) await refreshReadOnly();
  };

  const loadMoreTrades = async () => {
    if (!paperTrades) return;
    const result = await runAction(
      "ledger-more",
      () =>
        api.get<PaperTradeList>("/api/trading/paper-trades", {
          params: {
            status: tradeStatus,
            limit: 20,
            offset: paperTrades.items.length,
          },
        }),
      (data) => `Loaded ${data.data.items.length} more paper trades.`,
    );
    if (result) {
      setPaperTrades((current) =>
        current
          ? {
              ...result.data,
              items: [...current.items, ...result.data.items],
            }
          : result.data,
      );
    }
  };

  const loadRiskConfig = async () => {
    const result = await runAction(
      "risk-load",
      () => api.get<RiskConfig>("/api/trading/risk-config", tokenHeaders()),
      () => "Risk settings loaded from the backend.",
    );
    if (result) {
      setRiskConfig(result.data);
      setRiskPercent((result.data.risk_pct * 100).toString());
      setStartingBalance(result.data.starting_balance.toString());
      setMaxDailyLosses(result.data.max_daily_losses.toString());
    }
  };

  const saveRiskConfig = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const percent = Number(riskPercent);
    const balance = Number(startingBalance);
    const losses = Number(maxDailyLosses);
    if (
      !Number.isFinite(percent) ||
      percent < 0.25 ||
      percent > 2.5 ||
      !Number.isFinite(balance) ||
      balance <= 0 ||
      !Number.isInteger(losses) ||
      losses < 0 ||
      losses > 100
    ) {
      setFeedback({
        tone: "error",
        message:
          "Use risk 0.25–2.5%, a positive starting balance, and 0–100 whole daily losses.",
      });
      return;
    }
    const result = await runAction(
      "risk-save",
      () =>
        api.patch<RiskConfig>(
          "/api/trading/risk-config",
          {
            risk_pct: percent / 100,
            starting_balance: balance,
            max_daily_losses: losses,
          },
          tokenHeaders(),
        ),
      () => "Risk settings saved.",
    );
    if (result) setRiskConfig(result.data);
  };

  const sendTelegramTest = async () => {
    const result = await runAction(
      "telegram",
      () =>
        api.post("/api/trading/telegram/test", undefined, tokenHeaders()),
      () => "Telegram test message delivered.",
    );
    if (result) await refreshReadOnly();
  };

  const fetchQuote = async (trade: PaperTrade) => {
    const result = await runAction(
      `quote-${trade.id}`,
      () => api.get<{ price?: number }>(`/api/trading/price/${trade.symbol}`),
      (data) => (data.data.price ? `Latest quote loaded for ${trade.symbol}.` : `No quote returned for ${trade.symbol}.`),
    );
    if (result?.data.price) {
      setExitPrices((current) => ({
        ...current,
        [trade.id]: String(result.data.price),
      }));
    }
  };

  const closeTrade = async (trade: PaperTrade) => {
    const exitPrice = Number(exitPrices[trade.id]);
    if (!Number.isFinite(exitPrice) || exitPrice <= 0) {
      setFeedback({ tone: "error", message: "Enter a valid exit price." });
      return;
    }
    if (
      !window.confirm(
        `Close paper trade #${trade.id} at ${formatPrice(trade.symbol, exitPrice)}?`,
      )
    )
      return;
    const result = await runAction(
      `close-${trade.id}`,
      () =>
        api.post(
          `/api/trading/paper-trades/${trade.id}/close`,
          { exit_price: exitPrice },
          tokenHeaders(),
        ),
      () => `Paper trade #${trade.id} closed at the entered price.`,
    );
    if (result) {
      setClosingTradeId(null);
      await refreshReadOnly();
    }
  };

  const sendButtonBusy = (action: string) => busyAction === action;
  const latestBrief = briefs[0];

  return (
    <section className="space-y-4" aria-labelledby="trading-controls-title">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-5 w-5 text-flow-navy-4" aria-hidden="true" />
            <h2 id="trading-controls-title" className="text-xl font-semibold">
              Macro & paper controls
            </h2>
          </div>
          <p className="mt-1 text-sm text-flow-muted">
            Research briefs and simulated trades only. No live orders are placed.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          onClick={() => void refreshReadOnly()}
          disabled={loading || busyAction !== null}
          aria-label="Refresh macro, scheduler, and paper ledger data"
        >
          {loading ? (
            <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <RefreshCw className="mr-2 inline h-4 w-4" aria-hidden="true" />
          )}
          Refresh
        </Button>
      </div>

      <div className="rounded-xl border border-flow-border/60 bg-flow-surface/50 p-4">
        <label
          htmlFor="paper-control-token"
          className="mb-1 block text-xs font-medium uppercase tracking-wide text-flow-muted"
        >
          Backend control token
        </label>
        <div className="flex flex-col gap-2 sm:flex-row">
          <input
            id="paper-control-token"
            name="paper-control-token"
            type="password"
            autoComplete="off"
            spellCheck={false}
            value={controlToken}
            onChange={(event) => setControlToken(event.target.value)}
            className="min-w-0 flex-1 rounded-lg border border-flow-border/70 bg-flow-bg px-3 py-2 text-sm text-flow-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3"
            placeholder="Enter PAPER_RISK_CONFIG_TOKEN…"
          />
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => setControlToken("")}
            disabled={!controlToken}
          >
            Clear token
          </Button>
        </div>
        <p className="mt-2 text-xs text-flow-muted">
          Kept in this page’s memory only; it is not saved to browser storage.
        </p>
      </div>

      <div className="flex gap-2 overflow-x-auto border-b border-flow-border/60 pb-2" role="group" aria-label="Trading control sections">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            aria-pressed={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`shrink-0 rounded-lg px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3 ${
              activeTab === tab.id
                ? "bg-flow-navy/20 text-flow-navy-4"
                : "text-flow-muted hover:bg-flow-surface-2/60 hover:text-flow-text"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {readError && (
        <p
          role="alert"
          className="rounded-lg border border-flow-red/30 bg-flow-red/10 p-3 text-sm text-flow-red"
        >
          {readError}
        </p>
      )}
      {feedback && (
        <p
          role={feedback.tone === "error" ? "alert" : "status"}
          aria-live="polite"
          className={`rounded-lg border p-3 text-sm ${
            feedback.tone === "error"
              ? "border-flow-red/30 bg-flow-red/10 text-flow-red"
              : "border-flow-green/30 bg-flow-green/10 text-flow-green"
          }`}
        >
          {feedback.message}
        </p>
      )}

      {activeTab === "macro" && (
        <MacroPanel
          brief={latestBrief}
          history={briefs.slice(1)}
          sources={macroContext?.source_status ?? []}
          loading={loading}
          busy={sendButtonBusy("macro")}
          onRefresh={() => void refreshMacro()}
        />
      )}
      {activeTab === "scanner" && (
        <ScannerPanel
          status={scheduler}
          loading={loading}
          busy={sendButtonBusy("scanner")}
          onRun={() => void runBreakoutScan()}
        />
      )}
      {activeTab === "ledger" && (
        <LedgerPanel
          trades={paperTrades}
          performance={paperPerformance}
          status={tradeStatus}
          loading={loading}
          busyAction={busyAction}
          closingTradeId={closingTradeId}
          exitPrices={exitPrices}
          onStatusChange={setTradeStatus}
          onSync={() => void syncPaperTrades()}
          onStartClose={(trade) => {
            setClosingTradeId(trade.id);
            setExitPrices((current) => ({ ...current, [trade.id]: "" }));
          }}
          onCancelClose={() => setClosingTradeId(null)}
          onExitPriceChange={(id, value) =>
            setExitPrices((current) => ({ ...current, [id]: value }))
          }
          onFetchQuote={(trade) => void fetchQuote(trade)}
          onClose={(trade) => void closeTrade(trade)}
          onLoadMore={() => void loadMoreTrades()}
        />
      )}
      {activeTab === "risk" && (
        <RiskPanel
          config={riskConfig}
          riskPercent={riskPercent}
          startingBalance={startingBalance}
          maxDailyLosses={maxDailyLosses}
          loadingConfig={sendButtonBusy("risk-load")}
          saving={sendButtonBusy("risk-save")}
          telegramBusy={sendButtonBusy("telegram")}
          onLoad={loadRiskConfig}
          onSave={saveRiskConfig}
          onRiskPercentChange={setRiskPercent}
          onStartingBalanceChange={setStartingBalance}
          onMaxDailyLossesChange={setMaxDailyLosses}
          onTelegramTest={sendTelegramTest}
        />
      )}
    </section>
  );
}

function MacroPanel({
  brief,
  history,
  sources,
  loading,
  busy,
  onRefresh,
}: {
  brief?: MacroBrief;
  history: MacroBrief[];
  sources: MacroContext["source_status"];
  loading: boolean;
  busy: boolean;
  onRefresh: () => void;
}) {
  return (
    <div className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[1.4fr_0.8fr]">
        <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
              <h3 className="font-semibold">Latest XAUUSD brief</h3>
            </div>
            {brief && <Badge variant={biasVariant(brief.bias)}>{brief.bias}</Badge>}
          </div>
          {loading && !brief ? (
            <LoadingText>Loading macro brief…</LoadingText>
          ) : brief ? (
            <>
              <p className="mt-3 text-sm leading-6 text-flow-text">{brief.summary}</p>
              <div className="mt-4 flex flex-wrap gap-x-4 gap-y-2 text-xs text-flow-muted">
                <span>Status: {brief.status.replaceAll("_", " ")}</span>
                <span>Regime: {brief.regime.replaceAll("_", " ")}</span>
                <span>Evidence: {brief.evidence?.items?.length ?? 0} items</span>
                <span>Model: {brief.model || "not recorded"}</span>
              </div>
              <p className="mt-3 text-xs text-flow-muted">
                Generated {formatDate(brief.generated_at)} · valid until{" "}
                {formatDate(brief.valid_until)}
              </p>
              {brief.missing_inputs?.length ? (
                <details className="mt-4 rounded-lg border border-flow-border/60 bg-flow-bg/60 p-3">
                  <summary className="cursor-pointer text-xs font-medium text-flow-muted">
                    {brief.missing_inputs.length} evidence gap
                    {brief.missing_inputs.length === 1 ? "" : "s"}
                  </summary>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-xs text-flow-muted">
                    {brief.missing_inputs.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </details>
              ) : null}
            </>
          ) : (
            <p className="mt-3 text-sm text-flow-muted">
              No XAUUSD brief has been stored yet. Enter the control token to refresh macro evidence.
            </p>
          )}
          <Button
            className="mt-4"
            onClick={onRefresh}
            disabled={busy || loading}
            aria-label="Run a manual macro refresh"
          >
            {busy ? (
              <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <RefreshCw className="mr-2 inline h-4 w-4" aria-hidden="true" />
            )}
            {busy ? "Refreshing…" : "Run macro refresh"}
          </Button>
          <p className="mt-2 text-xs text-flow-muted">
            Refreshes configured evidence sources and generates research-only briefs; it does not create a trade.
          </p>
        </article>

        <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
          <div className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
            <h3 className="font-semibold">Macro data sources</h3>
          </div>
          {loading && !sources.length ? (
            <LoadingText>Loading sources…</LoadingText>
          ) : sources.length ? (
            <ul className="mt-3 divide-y divide-flow-border/50">
              {sources.map((source) => (
                <li
                  key={source.source}
                  className="flex items-center justify-between gap-3 py-2 text-sm"
                >
                  <span className="min-w-0 break-words text-flow-text">
                    {source.source.replaceAll("_", " ")}
                  </span>
                  <span className="shrink-0 text-xs text-flow-muted">
                    {source.status.replaceAll("_", " ")}
                    {source.records_count > 0 ? ` · ${source.records_count}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-3 text-sm text-flow-muted">
              No source status has been recorded yet.
            </p>
          )}
        </article>
      </div>

      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="mb-3 flex items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold">XAUUSD brief history</h3>
            <p className="mt-1 text-xs text-flow-muted">
              Latest stored context first; briefs remain non-actionable.
            </p>
          </div>
          <span className="text-xs tabular-nums text-flow-muted">
            {history.length + (brief ? 1 : 0)} loaded
          </span>
        </div>
        {!brief && !history.length ? (
          <p className="text-sm text-flow-muted">
            {loading ? "Loading brief history…" : "No brief history yet."}
          </p>
        ) : (
          <div className="divide-y divide-flow-border/50">
            {[brief, ...history].filter((item): item is MacroBrief => !!item).map((item) => (
              <div key={item.id} className="flex flex-col gap-2 py-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                  <p className="text-sm text-flow-text">{item.summary}</p>
                  <p className="mt-1 text-xs text-flow-muted">{formatDate(item.generated_at)}</p>
                </div>
                <Badge variant={biasVariant(item.bias)}>{item.bias}</Badge>
              </div>
            ))}
          </div>
        )}
      </article>
    </div>
  );
}

function ScannerPanel({
  status,
  loading,
  busy,
  onRun,
}: {
  status: SchedulerStatus | null;
  loading: boolean;
  busy: boolean;
  onRun: () => void;
}) {
  const nativeJob = status?.jobs.find((job) => job.id === "native_xauusd_breakout");
  return (
    <div className="grid gap-4 lg:grid-cols-[0.8fr_1.2fr]">
      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
          <h3 className="font-semibold">XAUUSD 15-minute breakout</h3>
        </div>
        <div className="mt-3 flex flex-wrap gap-2">
          <Badge variant={status?.native_breakout_enabled ? "green" : "gray"}>
            Scheduled {status?.native_breakout_enabled ? "enabled" : "disabled"}
          </Badge>
          <Badge variant={status?.running ? "green" : "yellow"}>
            Scheduler {status?.running ? "running" : "stopped"}
          </Badge>
        </div>
        <p className="mt-3 text-sm leading-6 text-flow-muted">
          Manual checks use the latest closed candle and pass any detected setup through the existing macro filter and paper ledger. A recorded trade may send a Telegram card.
        </p>
        <Button className="mt-4" onClick={onRun} disabled={busy || loading}>
          {busy ? (
            <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <Activity className="mr-2 inline h-4 w-4" aria-hidden="true" />
          )}
          {busy ? "Checking…" : "Run manual breakout check"}
        </Button>
      </article>

      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="flex items-center gap-2">
          <Clock3 className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
          <h3 className="font-semibold">Scheduler activity</h3>
        </div>
        {loading && !status ? (
          <LoadingText>Loading scheduler…</LoadingText>
        ) : status?.jobs.length ? (
          <div className="mt-3 space-y-2">
            {status.jobs.map((job) => (
              <div key={job.id} className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-flow-bg/50 p-3">
                <div className="min-w-0">
                  <p className="break-all text-sm font-medium">{job.id.replaceAll("_", " ")}</p>
                  <p className="mt-1 text-xs text-flow-muted">{job.trigger}</p>
                </div>
                <p className="text-right text-xs text-flow-muted">
                  Next: {job.next_run_at ? formatDate(job.next_run_at) : "not scheduled"}
                </p>
              </div>
            ))}
          </div>
        ) : (
          <p className="mt-3 text-sm text-flow-muted">
            {status?.running ? "No scheduled jobs were reported." : "Scheduler is not running."}
          </p>
        )}
        <div className="mt-4 border-t border-flow-border/60 pt-3 text-sm">
          <p className="font-medium">Latest native scan</p>
          {status?.last_native_scan ? (
            <p className="mt-1 text-xs text-flow-muted">
              {formatDate(status.last_native_scan.timestamp)} ·{" "}
              {status.last_native_scan.details?.status?.replaceAll("_", " ") || "unknown"} ·{" "}
              {status.last_native_scan.details?.trigger || "scheduled"}
            </p>
          ) : (
            <p className="mt-1 text-xs text-flow-muted">No scan has been recorded yet.</p>
          )}
          {nativeJob?.next_run_at && (
            <p className="mt-1 text-xs text-flow-muted">
              Native scanner next run: {formatDate(nativeJob.next_run_at)}
            </p>
          )}
        </div>
      </article>
    </div>
  );
}

function LedgerPanel({
  trades,
  performance,
  status,
  loading,
  busyAction,
  closingTradeId,
  exitPrices,
  onStatusChange,
  onSync,
  onStartClose,
  onCancelClose,
  onExitPriceChange,
  onFetchQuote,
  onClose,
  onLoadMore,
}: {
  trades: PaperTradeList | null;
  performance: PaperPerformance | null;
  status: string;
  loading: boolean;
  busyAction: string | null;
  closingTradeId: number | null;
  exitPrices: Record<number, string>;
  onStatusChange: (status: string) => void;
  onSync: () => void;
  onStartClose: (trade: PaperTrade) => void;
  onCancelClose: () => void;
  onExitPriceChange: (id: number, value: string) => void;
  onFetchQuote: (trade: PaperTrade) => void;
  onClose: (trade: PaperTrade) => void;
  onLoadMore: () => void;
}) {
  return (
    <div className="space-y-4">
      {performance && (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Metric label="Open" value={performance.open_trades} />
          <Metric label="Closed" value={performance.closed_trades} />
          <Metric label="Net paper P&L" value={formatCurrency(performance.net_pnl)} />
          <Metric label="Paper equity" value={formatCurrency(performance.current_equity)} />
        </div>
      )}
      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h3 className="font-semibold">Paper trade ledger</h3>
            <p className="mt-1 text-xs text-flow-muted">
              Open-trade sync may close entries when later candles reach their saved stop or target.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor="paper-trade-status" className="sr-only">
              Ledger status filter
            </label>
            <select
              id="paper-trade-status"
              value={status}
              onChange={(event) => onStatusChange(event.target.value)}
              className="rounded-lg border border-flow-border/70 bg-flow-bg px-3 py-2 text-sm text-flow-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3"
            >
              <option value="open">Open</option>
              <option value="closed">Closed</option>
              <option value="pending">Pending</option>
            </select>
            <Button
              variant="secondary"
              size="sm"
              onClick={onSync}
              disabled={busyAction !== null || loading}
            >
              {busyAction === "sync" ? (
                <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <RefreshCw className="mr-2 inline h-4 w-4" aria-hidden="true" />
              )}
              Sync outcomes
            </Button>
          </div>
        </div>
        {loading && !trades ? (
          <LoadingText>Loading paper trades…</LoadingText>
        ) : !trades?.items.length ? (
          <p className="mt-4 rounded-lg border border-dashed border-flow-border/70 p-5 text-center text-sm text-flow-muted">
            No {status} paper trades recorded.
          </p>
        ) : (
          <div className="mt-4 space-y-3">
            {trades.items.map((trade) => (
              <article key={trade.id} className="rounded-lg border border-flow-border/60 bg-flow-bg/50 p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h4 className="font-semibold">{trade.symbol}</h4>
                      <Badge variant={trade.side === "long" ? "green" : "red"}>{trade.side}</Badge>
                      <Badge variant={trade.status === "open" ? "yellow" : "gray"}>{trade.status}</Badge>
                    </div>
                    <p className="mt-1 text-xs text-flow-muted">
                      #{trade.id} · {trade.source_setup || trade.strategy_name} · {trade.timeframe || "—"} · {formatDate(trade.created_at)}
                    </p>
                  </div>
                  {trade.status === "open" && (
                    <Button
                      size="sm"
                      variant="secondary"
                      onClick={() =>
                        closingTradeId === trade.id
                          ? onCancelClose()
                          : onStartClose(trade)
                      }
                      disabled={busyAction !== null}
                    >
                      {closingTradeId === trade.id ? "Cancel close" : "Manual close"}
                    </Button>
                  )}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
                  <TradeValue label="Entry / fill" value={formatPrice(trade.symbol, trade.actual_fill ?? trade.requested_entry)} />
                  <TradeValue label="Stop" value={formatPrice(trade.symbol, trade.requested_stop)} />
                  <TradeValue label="Target" value={trade.requested_target === null ? "—" : formatPrice(trade.symbol, trade.requested_target)} />
                  <TradeValue
                    label={trade.status === "closed" ? "Net P&L" : "Planned risk"}
                    value={
                      trade.status === "closed"
                        ? formatCurrency(trade.net_pnl)
                        : trade.risk_pct === null
                          ? "—"
                          : `${(trade.risk_pct * 100).toFixed(2)}% · ${formatCurrency(trade.risk_amount)}`
                    }
                  />
                </div>
                {closingTradeId === trade.id && (
                  <div className="mt-4 rounded-lg border border-flow-border/60 bg-flow-surface/60 p-3">
                    <label htmlFor={`exit-price-${trade.id}`} className="mb-1 block text-xs text-flow-muted">
                      Manual exit price
                    </label>
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <input
                        id={`exit-price-${trade.id}`}
                        name={`exit-price-${trade.id}`}
                        type="number"
                        inputMode="decimal"
                        min="0"
                        step="any"
                        autoComplete="off"
                        value={exitPrices[trade.id] ?? ""}
                        onChange={(event) => onExitPriceChange(trade.id, event.target.value)}
                        className="min-w-0 flex-1 rounded-lg border border-flow-border/70 bg-flow-bg px-3 py-2 text-sm text-flow-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3"
                      />
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        onClick={() => onFetchQuote(trade)}
                        disabled={busyAction === `quote-${trade.id}`}
                      >
                        {busyAction === `quote-${trade.id}` ? "Loading…" : "Use latest quote"}
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        onClick={() => onClose(trade)}
                        disabled={busyAction === `close-${trade.id}`}
                      >
                        {busyAction === `close-${trade.id}` ? "Closing…" : "Confirm close"}
                      </Button>
                    </div>
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
        {trades && trades.total > trades.items.length && (
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <p className="text-xs text-flow-muted">
              Showing {trades.items.length} of {trades.total}.
            </p>
            <Button
              variant="secondary"
              size="sm"
              onClick={onLoadMore}
              disabled={busyAction !== null || loading}
            >
              {busyAction === "ledger-more" ? "Loading…" : "Load more"}
            </Button>
          </div>
        )}
      </article>
    </div>
  );
}

function RiskPanel({
  config,
  riskPercent,
  startingBalance,
  maxDailyLosses,
  loadingConfig,
  saving,
  telegramBusy,
  onLoad,
  onSave,
  onRiskPercentChange,
  onStartingBalanceChange,
  onMaxDailyLossesChange,
  onTelegramTest,
}: {
  config: RiskConfig | null;
  riskPercent: string;
  startingBalance: string;
  maxDailyLosses: string;
  loadingConfig: boolean;
  saving: boolean;
  telegramBusy: boolean;
  onLoad: () => void;
  onSave: (event: React.FormEvent<HTMLFormElement>) => void;
  onRiskPercentChange: (value: string) => void;
  onStartingBalanceChange: (value: string) => void;
  onMaxDailyLossesChange: (value: string) => void;
  onTelegramTest: () => void;
}) {
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
          <h3 className="font-semibold">Paper risk configuration</h3>
        </div>
        <p className="mt-2 text-sm text-flow-muted">
          These values affect simulated paper sizing and the daily-loss tag only. They are not a guarantee of realized risk.
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onClick={onLoad}
          disabled={loadingConfig}
        >
          {loadingConfig ? (
            <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
          ) : null}
          {loadingConfig ? "Loading…" : "Load protected settings"}
        </Button>
        {config ? (
          <>
            <p className="mt-3 text-xs text-flow-muted">
              Current configuration loaded from backend
              {config.updated_at ? ` · ${formatDate(config.updated_at)}` : ""}.
            </p>
            <form className="mt-4 space-y-3" onSubmit={onSave}>
              <NumberField
                id="risk-percent"
                label="Risk per paper trade (%)"
                value={riskPercent}
                min="0.25"
                max="2.5"
                step="0.05"
                onChange={onRiskPercentChange}
              />
              <NumberField
                id="starting-balance"
                label="Paper starting balance"
                value={startingBalance}
                min="0.01"
                step="0.01"
                onChange={onStartingBalanceChange}
              />
              <NumberField
                id="max-daily-losses"
                label="Maximum daily losses"
                value={maxDailyLosses}
                min="0"
                max="100"
                step="1"
                onChange={onMaxDailyLossesChange}
              />
              <Button type="submit" disabled={saving}>
                {saving ? "Saving…" : "Save risk settings"}
              </Button>
            </form>
          </>
        ) : (
          <p className="mt-3 text-xs text-flow-muted">
            Enter the backend control token above, then load settings to edit them.
          </p>
        )}
      </article>

      <article className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <div className="flex items-center gap-2">
          <MessageCircle className="h-4 w-4 text-flow-navy-4" aria-hidden="true" />
          <h3 className="font-semibold">Telegram delivery</h3>
        </div>
        <p className="mt-2 text-sm leading-6 text-flow-muted">
          Send one explicit test message to the configured Telegram chat. This does not create or close a trade.
        </p>
        <Button
          className="mt-4"
          variant="secondary"
          onClick={onTelegramTest}
          disabled={telegramBusy}
        >
          {telegramBusy ? (
            <LoaderCircle className="mr-2 inline h-4 w-4 animate-spin" aria-hidden="true" />
          ) : (
            <MessageCircle className="mr-2 inline h-4 w-4" aria-hidden="true" />
          )}
          {telegramBusy ? "Sending…" : "Send Telegram test"}
        </Button>
        <div className="mt-5 rounded-lg border border-flow-yellow/30 bg-flow-yellow/10 p-3 text-xs text-flow-yellow">
          The control token and Telegram credentials remain server-side or in page memory; none are returned by this request.
        </div>
      </article>
    </div>
  );
}

function NumberField({
  id,
  label,
  value,
  min,
  max,
  step,
  onChange,
}: {
  id: string;
  label: string;
  value: string;
  min: string;
  max?: string;
  step: string;
  onChange: (value: string) => void;
}) {
  return (
    <label htmlFor={id} className="block text-xs text-flow-muted">
      {label}
      <input
        id={id}
        name={id}
        type="number"
        inputMode="decimal"
        autoComplete="off"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        className="mt-1 w-full rounded-lg border border-flow-border/70 bg-flow-bg px-3 py-2 text-sm text-flow-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3"
      />
    </label>
  );
}

function Metric({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border border-flow-border/60 bg-flow-surface/60 p-3">
      <p className="text-xs uppercase tracking-wide text-flow-muted">{label}</p>
      <p className="mt-1 text-lg font-semibold tabular-nums">{value}</p>
    </div>
  );
}

function TradeValue({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <p className="text-flow-muted">{label}</p>
      <p className="mt-1 break-words font-mono text-flow-text">{value}</p>
    </div>
  );
}

function LoadingText({ children }: { children: string }) {
  return (
    <p className="mt-3 inline-flex items-center gap-2 text-sm text-flow-muted" role="status">
      <LoaderCircle className="h-4 w-4 animate-spin" aria-hidden="true" />
      {children}
    </p>
  );
}

function apiErrorMessage(error: unknown) {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
  }
  return error instanceof Error ? error.message : "The request failed. Try again.";
}

function biasVariant(bias: string): "green" | "red" | "yellow" | "gray" {
  if (bias === "bullish") return "green";
  if (bias === "bearish") return "red";
  if (bias === "neutral") return "yellow";
  return "gray";
}

function formatPrice(symbol: string, value: number) {
  const digits = symbol === "XAUUSD" ? 2 : 5;
  return new Intl.NumberFormat(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: digits,
  }).format(value);
}

function formatCurrency(value: number | null) {
  return value === null
    ? "—"
    : new Intl.NumberFormat(undefined, {
        style: "currency",
        currency: "USD",
        maximumFractionDigits: 2,
      }).format(value);
}

function formatDate(value: string) {
  const date = new Date(value);
  return Number.isNaN(date.getTime())
    ? value
    : new Intl.DateTimeFormat(undefined, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(date);
}
