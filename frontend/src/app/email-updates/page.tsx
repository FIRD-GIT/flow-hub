"use client";

import { Mail, RefreshCw, Check, X, Link2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useEmailUpdates } from "@/hooks/useEmailUpdates";

export default function EmailUpdatesPage() {
  const { updates, setup, loading, error, syncing, syncMsg, review, sync } = useEmailUpdates();
  const [filter, setFilter] = useState<string>("all");

  useEffect(() => {
    if (!syncMsg) return;
    const t = setTimeout(() => { /* syncMsg cleared on next sync */ }, 8000);
    return () => clearTimeout(t);
  }, [syncMsg]);

  const filtered = useMemo(() => {
    if (filter === "all") return updates;
    return updates.filter((u) => u.review_status === filter);
  }, [updates, filter]);

  return (
    <div className="min-h-screen p-6">
      <header className="mb-8 flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <Mail className="w-8 h-8 text-flow-navy-4" />
          <div>
            <h1 className="text-3xl font-bold">Email Updates</h1>
            <p className="text-flow-muted mt-1">Application-related emails → status suggestions</p>
          </div>
        </div>
        <Button onClick={sync} disabled={syncing || !setup?.configured}>
          <RefreshCw className={`w-4 h-4 mr-2 inline ${syncing ? "animate-spin" : ""}`} />
          {syncing ? "Scanning…" : "Scan inbox"}
        </Button>
      </header>

      {error && <div className="mb-6 rounded-lg border border-flow-red/30 bg-flow-red/10 p-4 text-flow-red">{error}</div>}
      {syncMsg && <div className="mb-6 rounded-lg border border-flow-navy/30 bg-flow-navy/10 p-4 text-flow-navy-4">{syncMsg}</div>}

      {setup && !setup.configured && (
        <div className="mb-6 rounded-lg border border-yellow-500/30 bg-yellow-500/10 p-4 text-yellow-300">
          <p className="font-semibold mb-2">Gmail is not configured.</p>
          <ul className="list-disc list-inside text-sm space-y-1">
            {setup.setup_steps.map((step, i) => <li key={i}>{step}</li>)}
          </ul>
        </div>
      )}

      <div className="flex gap-2 mb-6 flex-wrap">
        {["all", "pending", "approved", "dismissed", "unmatched"].map((s) => (
          <button key={s} onClick={() => setFilter(s)}
            className={`px-3 py-1.5 rounded-full text-xs border ${filter === s ? "bg-flow-navy text-white border-flow-navy" : "border-flow-border/60 text-flow-muted hover:border-flow-navy-3/60 hover:text-flow-text"}`}>
            {s === "all" ? "All" : s}
          </button>
        ))}
      </div>

      {loading ? <p className="text-flow-muted">Loading…</p> : filtered.length === 0 ? (
        <div className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-8 text-center text-flow-muted">
          {setup?.configured ? "No email updates found. Click Scan inbox to check." : "Configure Gmail above to start scanning."}
        </div>
      ) : (
        <div className="space-y-3">
          {filtered.map((u) => (
            <article key={u.id} className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="font-semibold text-flow-text truncate">{u.subject || "(no subject)"}</h3>
                    <Badge variant={u.review_status === "approved" ? "green" : u.review_status === "dismissed" ? "red" : u.review_status === "unmatched" ? "gray" : "blue"}>
                      {u.review_status}
                    </Badge>
                    <Badge variant="gray">{u.detected_category}</Badge>
                    {u.proposed_status && <Badge variant="yellow">→ {u.proposed_status}</Badge>}
                  </div>
                  <p className="text-flow-muted text-sm">{u.sender}</p>
                  {u.rationale && <p className="text-flow-navy-4 text-xs mt-1">{u.rationale}</p>}
                  {u.body_excerpt && <p className="text-flow-muted text-xs mt-2 line-clamp-2">{u.body_excerpt}</p>}
                  {u.job_id && <p className="text-flow-green text-xs mt-1">Linked to job #{u.job_id}</p>}
                </div>
                <div className="flex gap-2 shrink-0">
                  {u.review_status === "pending" && (
                    <>
                      <Button variant="secondary" onClick={() => review(u.id, "approved")}><Check className="w-4 h-4" /></Button>
                      <Button variant="secondary" onClick={() => review(u.id, "dismissed")}><X className="w-4 h-4" /></Button>
                    </>
                  )}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
