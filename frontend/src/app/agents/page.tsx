"use client";

import { Activity, RefreshCw, Users } from "lucide-react";
import { useAgents } from "@/hooks/useAgents";
import { Agent } from "@/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { usePageMeta } from "@/components/layout/AppShell";

export default function AgentsPage() {
  const { agents, loading, error, refetch } = useAgents();

  usePageMeta({ title: "Agent Dashboard" });

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <Activity className="h-7 w-7 text-flow-navy-4" aria-hidden="true" />
            <h2 className="text-display-lg text-flow-text">Agent Dashboard</h2>
          </div>
          <p className="mt-2 text-flow-muted">
            Live roster and recorded activity from the Flow Hub backend.
          </p>
        </div>
        <Button
          variant="secondary"
          onClick={() => void refetch()}
          disabled={loading}
        >
          <RefreshCw
            className={`mr-2 h-4 w-4 ${loading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          {loading ? "Refreshing…" : "Refresh"}
        </Button>
      </header>

      {error && (
        <p
          role="alert"
          className="rounded-lg border border-flow-red/30 bg-flow-red/10 p-4 text-sm text-flow-red"
        >
          Could not load agents: {error}. Check the Health page and retry.
        </p>
      )}

      {loading && agents.length === 0 ? (
        <div className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-6 text-sm text-flow-muted" role="status">
          Loading agents…
        </div>
      ) : agents.length === 0 && !error ? (
        <div className="rounded-xl border border-dashed border-flow-border/70 bg-flow-surface/40 p-8 text-center">
          <Users className="mx-auto h-8 w-8 text-flow-muted" aria-hidden="true" />
          <h3 className="mt-3 font-semibold">No agents configured</h3>
          <p className="mt-1 text-sm text-flow-muted">
            Initialize departments in the FLO Command Centre to populate the roster.
          </p>
        </div>
      ) : (
        <section aria-label="Agent roster" className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
          {agents.map((agent) => (
            <AgentCard key={agent.id} agent={agent} />
          ))}
        </section>
      )}
    </div>
  );
}

function AgentCard({ agent }: { agent: Agent }) {
  return (
    <article className="min-w-0 rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="break-words font-semibold">{agent.name}</h3>
          <p className="mt-1 break-words text-sm capitalize text-flow-muted">
            {agent.type.replaceAll("_", " ")}
            {agent.department ? ` · ${agent.department}` : ""}
          </p>
        </div>
        <Badge variant={statusVariant(agent.status)}>{agent.status}</Badge>
      </div>
      <dl className="mt-4 grid grid-cols-2 gap-3 text-xs">
        <div>
          <dt className="text-flow-muted">Tasks completed</dt>
          <dd className="mt-1 text-sm font-medium tabular-nums">
            {agent.tasks_completed}
          </dd>
        </div>
        <div>
          <dt className="text-flow-muted">Success rate</dt>
          <dd className="mt-1 text-sm font-medium tabular-nums">
            {agent.success_rate.toFixed(1)}%
          </dd>
        </div>
        <div className="col-span-2">
          <dt className="text-flow-muted">Last active</dt>
          <dd className="mt-1 text-flow-text">
            {agent.last_active ? formatDate(agent.last_active) : "No activity recorded"}
          </dd>
        </div>
      </dl>
    </article>
  );
}

function statusVariant(status: string): "green" | "yellow" | "red" | "gray" {
  if (status === "active") return "green";
  if (status === "busy" || status === "in_progress") return "yellow";
  if (status === "failed") return "red";
  return "gray";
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
