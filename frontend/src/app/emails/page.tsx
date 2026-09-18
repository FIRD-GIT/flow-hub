"use client";

import { Check, Mail, RefreshCw, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useEmailUpdates, EmailUpdate } from "@/hooks/useEmailUpdates";

const REVIEW_FILTERS = ["all", "pending", "approved", "dismissed", "unmatched"] as const;
const CATEGORY_LABELS: Record<string, string> = {
  confirmation: "Confirmation", assessment: "Assessment", interview: "Interview",
  offer: "Offer", rejection: "Rejection", action_required: "Action required", other: "Other",
};
const categoryVariant: Record<string, "green" | "yellow" | "red" | "blue" | "gray"> = {
  confirmation: "blue", assessment: "yellow", interview: "yellow",
  offer: "green", rejection: "red", action_required: "yellow", other: "gray",
};

export default function EmailsPage() {
  const { updates, setup, loading, error, syncing, syncMsg, review, sync, clearSyncMsg } = useEmailUpdates();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<string>("all");

  useEffect(() => {
    if (!syncMsg) return;
    const t = setTimeout(() => clearSyncMsg(), 6000);
    return () => clearTimeout(t);
  }, [syncMsg, clearSyncMsg]);

  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return updates.filter((u) =>
      (status === "all" || u.review_status === status) &&
      (!q || `${u.sender ?? ""} ${u.subject ?? ""} ${u.body_excerpt ?? ""}`.toLowerCase().includes(q))
    );
  }, [updates, search, status]);

  return (
    <div className="min-h-screen">
      <header className="mb-8 flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <Mail className="w-8 h-8 text-flow-navy-4" />
          <div>
            <h1 className="text-display-lg text-flow-text">Email Updates</h1>
            <p className="text-body-md text-flow-muted mt-1">Application-related emails — review status suggestions</p>
          </div>
        </div>
        <Button onClick={() => sync()} disabled={syncing || !setup?.configured}>
          <RefreshCw className={`w-4 h-4 mr-2 inline ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Syncing…" : "Sync Gmail"}
        </Button>
      </header>

      {error && <div className="mb-6 rounded-lg border border-flow-red/30 bg-flow-red/10 p-4 text-flow-red">{error}</div>}
      {syncMsg && <div className="mb-6 rounded-lg border border-flow-navy/30 bg-flow-navy/10 p-4 text-flow-navy-4">{syncMsg}</div>}

      {setup && !setup.configured && (
        <div className="mb-6 rounded-lg border border-yellow-500/30 bg-yellow-500/10 p-4">
          <p className="text-yellow-300 font-semibold mb-2">Gmail is not configured</p>
          <ul className="list-disc list-inside text-yellow-200 text-sm space-y-1">
            {setup.setup_steps.map((step, i) => <li key={i}>{step}</li>)}
          </ul>
        </div>
      )}

      <div className="flex gap-3 mb-6 flex-wrap">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-flow-muted" />
          <input placeholder="Search…" value={search} onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-flow-bg border border-flow-border/60 rounded-lg pl-10 pr-3 py-2 text-flow-text" />
        </div>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-flow-bg border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text">
          {REVIEW_FILTERS.map((s) => <option key={s} value={s}>{s === "all" ? "All" : s}</option>)}
        </select>
      </div>

      {loading ? <p className="text-flow-muted">Loading…</p> : filtered.length === 0 ? (
        <div className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-8 text-center text-flow-muted">
          No email updates. {setup?.configured ? "Click Sync Gmail to check for new messages." : "Configure Gmail to enable syncing."}
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((u) => (
            <article key={u.id} className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="font-semibold text-flow-text truncate">{u.subject ?? "(no subject)"}</h3>
                    <Badge variant={categoryVariant[u.detected_category] ?? "gray"}>
                      {CATEGORY_LABELS[u.detected_category] ?? u.detected_category}
                    </Badge>
                    <Badge variant={u.review_status === "pending" ? "yellow" : u.review_status === "approved" ? "green" : "gray"}>
                      {u.review_status}
                    </Badge>
                  </div>
                  <p className="text-flow-muted text-sm">{u.sender}</p>
                  {u.body_excerpt && <p className="text-flow-text text-sm mt-1 line-clamp-2">{u.body_excerpt}</p>}
                  {u.rationale && <p className="text-flow-navy-4 text-xs mt-1">{u.rationale}</p>}
                  {u.proposed_status && <p className="text-flow-green text-xs mt-1">Proposed status: {u.proposed_status}{u.job_id ? ` (job #${u.job_id})` : " (unmatched)"}</p>}
                </div>
                {u.review_status === "pending" && (
                  <div className="flex gap-2 shrink-0">
                    <Button variant="secondary" onClick={() => review(u.id, "approved")}><Check className="w-4 h-4" /></Button>
                    <Button variant="secondary" onClick={() => review(u.id, "dismissed")}><X className="w-4 h-4" /></Button>
                  </div>
                )}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
