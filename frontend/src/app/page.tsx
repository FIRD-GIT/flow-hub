"use client";

import { Activity, Briefcase, TrendingUp, HeartPulse } from "lucide-react";
import Link from "next/link";
import { useJobs } from "@/hooks/useJobs";
import { useTrading } from "@/hooks/useTrading";
import { useHealth } from "@/hooks/useHealth";
import { useAgents } from "@/hooks/useAgents";

export default function Dashboard() {
  const jobs = useJobs();
  const trading = useTrading();
  const health = useHealth();
  const agents = useAgents();
  const healthyChecks = health.healthChecks.filter((check) => check.status === "green").length;
  const unhealthyChecks = health.healthChecks.some((check) => check.status === "red");
  const warningChecks = health.healthChecks.some((check) => check.status === "yellow");
  const healthLabel = health.loading
    ? "Checking…"
    : health.error
      ? "Unavailable"
      : health.healthChecks.length === 0
        ? "No checks recorded"
        : `${healthyChecks} / ${health.healthChecks.length} healthy`;
  const healthColor = health.error || unhealthyChecks
    ? "text-flow-red"
    : warningChecks || health.healthChecks.length === 0
      ? "text-flow-yellow"
      : "text-flow-green";

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <Link href="/jobs" className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3">
          <div className="h-full bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 transition-colors hover:border-flow-navy-3/60">
          <div className="flex items-center gap-3 mb-4">
            <Briefcase className="w-6 h-6 text-flow-navy-4" />
            <h2 className="text-lg font-semibold text-flow-text">Job Tracker</h2>
          </div>
          <p className="text-flow-muted">Track graduate job applications</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">
            {jobs.loading ? "Loading…" : jobs.summary ? jobs.summary.total : "Unavailable"}
          </div>
          </div>
        </Link>

        <Link href="/trading" className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3">
          <div className="h-full bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 transition-colors hover:border-flow-navy-3/60">
          <div className="flex items-center gap-3 mb-4">
            <TrendingUp className="w-6 h-6 text-flow-green" />
            <h2 className="text-lg font-semibold text-flow-text">Trading</h2>
          </div>
          <p className="text-flow-muted">Paper-only signal history</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">
            {trading.loading ? "Loading…" : trading.performance ? trading.performance.total_signals : "Unavailable"}
          </div>
          </div>
        </Link>

        <Link href="/health" className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3">
          <div className="h-full bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 transition-colors hover:border-flow-navy-3/60">
          <div className="flex items-center gap-3 mb-4">
            <HeartPulse className="w-6 h-6 text-flow-red" />
            <h2 className="text-lg font-semibold text-flow-text">Health</h2>
          </div>
          <p className="text-flow-muted">Service monitoring</p>
          <div className={`mt-4 text-xl font-bold ${healthColor}`} role="status">
            {healthLabel}
          </div>
          </div>
        </Link>

        <Link href="/agents" className="rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-flow-navy-3">
          <div className="h-full bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6 transition-colors hover:border-flow-navy-3/60">
          <div className="flex items-center gap-3 mb-4">
            <Activity className="w-6 h-6 text-flow-navy-4" />
            <h2 className="text-lg font-semibold text-flow-text">Agents</h2>
          </div>
          <p className="text-flow-muted">Multi-agent workforce</p>
          <div className="mt-4 text-2xl font-bold text-flow-text">
            {agents.loading ? "Loading…" : agents.error ? "Unavailable" : agents.agents.length}
          </div>
          </div>
        </Link>
      </div>
      <div className="mt-6 bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <Briefcase className="w-6 h-6 text-flow-navy-4" aria-hidden="true" />
              <h2 className="text-lg font-semibold text-flow-text">Applications needing attention</h2>
            </div>
            <p className="text-flow-muted mt-2">
              {jobs.loading
                ? "Loading follow-up queue…"
                : jobs.error
                  ? "Follow-up queue unavailable. Check the Health page and retry."
                  : `${jobs.followUps.length} follow-up${jobs.followUps.length === 1 ? "" : "s"} in the read-only queue`}
            </p>
          </div>
          <Link href="/jobs" className="shrink-0 text-flow-navy-4 text-sm hover:underline">Open Job Tracker</Link>
        </div>
        {jobs.followUps.length > 0 && (
          <ul className="mt-4 space-y-2 text-sm">
            {jobs.followUps.slice(0, 3).map((item) => (
              <li key={item.id} className="border-t border-flow-border/60 pt-2 first:border-t-0 first:pt-0">
                <span className="font-medium">{item.company}</span>
                <span className="text-flow-muted"> · {item.role}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}