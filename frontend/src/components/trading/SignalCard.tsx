import { Info, TrendingUp, TrendingDown } from "lucide-react";
import { Badge } from "../ui/Badge";

interface SignalCardProps {
  symbol: string;
  signalType: "long" | "short";
  entry: number;
  stopLoss: number;
  takeProfit: number;
  confidence: number;
  timestamp: string;
  outcome?: string;
  smcReasons?: string | null;
}

export function SignalCard({
  symbol,
  signalType,
  entry,
  stopLoss,
  takeProfit,
  confidence,
  timestamp,
  outcome,
  smcReasons,
}: SignalCardProps) {
  const isLong = signalType === "long";

  const outcomeVariant: Record<string, "green" | "yellow" | "red" | "gray"> = {
    won: "green",
    pending: "yellow",
    lost: "red",
    expired: "gray",
    cancelled: "gray",
  };

  const rationaleLabels: Record<string, string> = {
    structure_uptrend: "Uptrend market structure",
    structure_downtrend: "Downtrend market structure",
    buy_side_sweep: "Buy-side liquidity sweep",
    sell_side_sweep: "Sell-side liquidity sweep",
    liquidity_bias_long: "Liquidity supports a long bias",
    liquidity_bias_short: "Liquidity supports a short bias",
    "liquidity_sweep:buy": "Buy-side liquidity sweep",
    "liquidity_sweep:sell": "Sell-side liquidity sweep",
  };
  const reasons = smcReasons
    ? smcReasons.split(",").map((reason) => reason.trim()).filter(Boolean)
    : [];

  return (
    <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          {isLong ? (
            <TrendingUp className="w-5 h-5 text-flow-green" />
          ) : (
            <TrendingDown className="w-5 h-5 text-flow-red" />
          )}
          <span className="font-semibold">{symbol}</span>
        </div>
        <Badge variant={isLong ? "green" : "red"}>
          {signalType.toUpperCase()}
        </Badge>
      </div>

      <div className="grid grid-cols-3 gap-4 text-sm">
        <div>
          <span className="text-flow-muted">Entry</span>
            <p className="font-mono">{formatPrice(entry)}</p>
        </div>
        <div>
          <span className="text-flow-muted">Stop Loss</span>
            <p className="font-mono text-flow-red">{formatPrice(stopLoss)}</p>
        </div>
        <div>
          <span className="text-flow-muted">Take Profit</span>
            <p className="font-mono text-flow-green">{formatPrice(takeProfit)}</p>
        </div>
      </div>

      <div className="mt-4 border-t border-flow-border/60 pt-3">
        <div className="flex items-center gap-2 text-flow-muted text-xs uppercase tracking-wide">
          <Info className="w-3.5 h-3.5 text-flow-navy-4" />
          <span>Signal rationale</span>
        </div>
        {reasons.length > 0 ? (
          <ul className="mt-2 space-y-1 text-sm text-flow-text">
            {reasons.map((reason) => (
              <li key={reason}>• {rationaleLabels[reason] ?? reason.replaceAll("_", " ")}</li>
            ))}
          </ul>
        ) : (
          <p className="mt-2 text-sm text-flow-muted">No rationale recorded.</p>
        )}
      </div>

      <div className="flex items-center justify-between mt-3 text-flow-muted text-xs">
        <span>Confidence: {(confidence * 100).toFixed(0)}%</span>
        {outcome && (
          <Badge variant={outcomeVariant[outcome] ?? "gray"}>
            {outcome}
          </Badge>
        )}
        <span>{formatLocalTimestamp(timestamp)}</span>
      </div>
      <p className="mt-3 text-[11px] text-flow-muted">Alerts only — not financial advice.</p>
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
