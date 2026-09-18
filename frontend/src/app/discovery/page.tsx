"use client";

import { Briefcase, ExternalLink, Eye, RefreshCw, Search, Star, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { useDiscovery, Opportunity } from "@/hooks/useDiscovery";

const STATUS_FILTERS = ["all", "new", "reviewing", "saved", "dismissed", "converted"] as const;
const statusVariant: Record<Opportunity["status"], "green" | "yellow" | "red" | "blue" | "gray"> = {
  new: "blue", reviewing: "yellow", saved: "green", dismissed: "gray", converted: "green",
};

export default function DiscoveryPage() {
  const { opportunities, sources, loading, error, refreshing, updateStatus, convert, refresh } = useDiscovery();
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<string>("all");
  const [refreshMsg, setRefreshMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!refreshMsg) return;
    const t = setTimeout(() => setRefreshMsg(null), 5000);
    return () => clearTimeout(t);
  }, [refreshMsg]);

  const filtered = useMemo(() => {
    const q = search.toLowerCase();
    return opportunities.filter((o) =>
      (status === "all" || o.status === status) &&
      (!q || `${o.company} ${o.title} ${o.location ?? ""}`.toLowerCase().includes(q))
    );
  }, [opportunities, search, status]);

  const onRefresh = async () => {
    const r = await refresh();
    setRefreshMsg(`Refreshed: ${r.inserted} new, ${r.skipped_existing} existing, ${r.skipped_no_match} no match.`);
  };

  return (
    <div className="min-h-screen">
      <header className="mb-8 flex items-start justify-between gap-4 flex-wrap">
        <div className="flex items-center gap-3">
          <Briefcase className="w-8 h-8 text-flow-navy-4" />
          <div>
            <h1 className="text-display-lg text-flow-text">Discovery Inbox</h1>
            <p className="text-body-md text-flow-muted mt-1">New matching roles from configured sources</p>
          </div>
        </div>
        <Button onClick={onRefresh} disabled={refreshing}>
          <RefreshCw className={`w-4 h-4 mr-2 inline ${refreshing ? "animate-spin" : ""}`} />
          {refreshing ? "Refreshing…" : "Refresh sources"}
        </Button>
      </header>
      {error && <div className="mb-6 rounded-lg border border-flow-red/30 bg-flow-red/10 p-4 text-flow-red">{error}</div>}
      {refreshMsg && <div className="mb-6 rounded-lg border border-flow-navy/30 bg-flow-navy/10 p-4 text-flow-navy-4">{refreshMsg}</div>}
      {sources && (
        <div className="mb-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-4">
          <p className="text-flow-muted text-sm">
            Configured sources: {sources.greenhouse_count} Greenhouse board{sources.greenhouse_count === 1 ? "" : "s"}
            {sources.greenhouse_boards.length > 0 && <span className="ml-2 text-flow-text">({sources.greenhouse_boards.join(", ")})</span>}
          </p>
        </div>
      )}
      <div className="flex gap-3 mb-6 flex-wrap">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-flow-muted" />
          <input placeholder="Search…" value={search} onChange={(e) => setSearch(e.target.value)}
            className="w-full bg-flow-bg border border-flow-border/60 rounded-lg pl-10 pr-3 py-2 text-flow-text" />
        </div>
        <select value={status} onChange={(e) => setStatus(e.target.value)} className="bg-flow-bg border border-flow-border/60 rounded-lg px-3 py-2 text-flow-text">
          {STATUS_FILTERS.map((s) => <option key={s} value={s}>{s === "all" ? "All statuses" : s}</option>)}
        </select>
      </div>
      {loading ? <p className="text-flow-muted">Loading…</p> : filtered.length === 0 ? (
        <div className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-8 text-center text-flow-muted">No matching opportunities.</div>
      ) : (
        <div className="space-y-3">
          {filtered.map((opp) => (
            <article key={opp.id} className="rounded-lg bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 p-4">
              <div className="flex items-start justify-between gap-4">
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 mb-1">
                    <h3 className="font-semibold text-flow-text truncate">{opp.title}</h3>
                    <Badge variant={statusVariant[opp.status]}>{opp.status}</Badge>
                  </div>
                  <p className="text-flow-muted text-sm">{opp.company}{opp.location ? ` · ${opp.location}` : ""}</p>
                  {opp.match_reason && <p className="text-flow-navy-4 text-xs mt-1">{opp.match_reason}</p>}
                </div>
                <div className="flex gap-2 shrink-0">
                  {opp.url && <a href={opp.url} target="_blank" rel="noreferrer" className="text-flow-navy-4 hover:underline"><ExternalLink className="w-4 h-4" /></a>}
                  {opp.status !== "converted" && (<>
                    <Button variant="secondary" onClick={() => updateStatus(opp.id, "reviewing")}><Eye className="w-4 h-4" /></Button>
                    <Button variant="secondary" onClick={() => updateStatus(opp.id, "saved")}><Star className="w-4 h-4" /></Button>
                    <Button variant="secondary" onClick={() => convert(opp.id)}><Briefcase className="w-4 h-4" /></Button>
                    <Button variant="secondary" onClick={() => updateStatus(opp.id, "dismissed")}><X className="w-4 h-4" /></Button>
                  </>)}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
