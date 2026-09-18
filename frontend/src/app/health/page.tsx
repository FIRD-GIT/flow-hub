"use client";

import { HeartPulse, RefreshCw } from "lucide-react";
import { useHealth } from "@/hooks/useHealth";
import { HealthCard } from "@/components/health/HealthCard";
import { HealthCheck } from "@/types";

export default function HealthPage() {
  const { healthChecks, loading, error, refetch } = useHealth();

  return (
    <div className="min-h-screen">
      <header className="mb-8 flex items-start justify-between gap-4 flex-wrap">
        <div>
          <div className="flex items-center gap-3">
            <HeartPulse className="w-8 h-8 text-flow-red" />
            <h1 className="text-display-lg text-flow-text">Health Checks</h1>
          </div>
          <p className="text-body-md text-flow-muted mt-2">
            Monitor all services, agents, and external APIs
          </p>
        </div>
        <button
          onClick={refetch}
          disabled={loading}
          className="inline-flex items-center gap-2 bg-flow-surface/80 backdrop-blur-xs text-flow-text border border-flow-border/60 rounded-lg px-4 py-2 text-sm font-semibold disabled:opacity-50 hover:border-flow-navy-3/40 transition-colors"
        >
          <RefreshCw className="w-4 h-4" />
          Refresh
        </button>
      </header>

      {error && (
        <div className="mb-6 bg-flow-red/10 border border-flow-red/30 text-flow-red rounded-lg p-4">
          Could not load health checks: {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {loading && (
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
            <p className="text-flow-muted">Loading health status...</p>
          </div>
        )}

        {!loading && healthChecks.length === 0 && !error && (
          <div className="bg-flow-surface/60 backdrop-blur-xs border border-flow-border/60 rounded-xl p-6">
            <p className="text-flow-muted">No health checks recorded yet.</p>
            <p className="text-flow-muted text-xs mt-2">
              The scheduler records checks every minute; press Refresh to re-check.
            </p>
          </div>
        )}

        {(healthChecks as HealthCheck[]).map((check) => (
          <HealthCard
            key={`${check.service_name}-${check.last_check}`}
            serviceName={check.service_name}
            serviceType={check.service_type}
            status={check.status}
            responseTime={check.response_time_ms ?? undefined}
            lastCheck={formatCheckTime(check.last_check)}
          />
        ))}
      </div>
    </div>
  );
}

function formatCheckTime(timestamp: string) {
  const date = new Date(timestamp);
  return Number.isNaN(date.getTime())
    ? timestamp
    : date.toLocaleString([], { dateStyle: "medium", timeStyle: "short" });
}