"use client";

import { useCallback, useEffect, useState } from "react";
import { RefreshCw, Settings as SettingsIcon } from "lucide-react";
import { api } from "@/lib/api";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { usePageMeta } from "@/components/layout/AppShell";

type Integration = {
  name: string;
  status: string;
  detail: string;
};

type MacroContext = {
  source_status: { source: string; status: string; records_count: number }[];
};

export default function SettingsPage() {
  const [integrations, setIntegrations] = useState<Integration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  usePageMeta({ title: "Settings" });

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    const [ai, discovery, email, macro] = await Promise.allSettled([
      api.get<{ configured: boolean; status: string; model: string }>(
        "/api/flow/ai-status",
      ),
      api.get<{ greenhouse_count: number; greenhouse_boards: string[] }>(
        "/api/discovery/sources",
      ),
      api.get<{ configured: boolean }>("/api/email-updates/setup"),
      api.get<MacroContext>("/api/trading/macro-context"),
    ]);

    const next: Integration[] = [];
    if (ai.status === "fulfilled") {
      next.push({
        name: "FLOW AI",
        status: ai.value.data.status,
        detail: ai.value.data.configured
          ? `Configured model: ${ai.value.data.model}`
          : "No provider key configured on the backend",
      });
    }
    if (discovery.status === "fulfilled") {
      const { greenhouse_count: count, greenhouse_boards: boards } =
        discovery.value.data;
      next.push({
        name: "Job discovery",
        status: count ? "configured" : "not_configured",
        detail: count
          ? `${count} configured board${count === 1 ? "" : "s"}: ${boards.join(", ")}`
          : "No Greenhouse boards configured",
      });
    }
    if (email.status === "fulfilled") {
      next.push({
        name: "Gmail updates",
        status: email.value.data.configured ? "configured" : "not_configured",
        detail: email.value.data.configured
          ? "Gmail credentials are configured"
          : "Gmail credentials are not configured",
      });
    }
    if (macro.status === "fulfilled") {
      const sourceStatuses = macro.value.data.source_status;
      const healthy = sourceStatuses.filter(
        (source) => source.status === "healthy",
      ).length;
      next.push({
        name: "Macro evidence",
        status: sourceStatuses.length ? `${healthy}/${sourceStatuses.length} healthy` : "not_checked",
        detail: sourceStatuses.length
          ? `${sourceStatuses.reduce((total, source) => total + source.records_count, 0)} records reported across sources`
          : "No macro-source checks have been recorded",
      });
    }
    const failed = [ai, discovery, email, macro].some(
      (result) => result.status === "rejected",
    );
    setIntegrations(next);
    if (failed) {
      setError("Some integration statuses could not be loaded. Retry or inspect Health Checks.");
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <div className="flex items-center gap-3">
            <SettingsIcon className="h-7 w-7 text-flow-muted" aria-hidden="true" />
            <h2 className="text-display-lg text-flow-text">Settings</h2>
          </div>
          <p className="mt-2 text-flow-muted">
            Integration status and backend-managed configuration.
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
          {loading ? "Checking…" : "Refresh"}
        </Button>
      </header>

      <section className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <h3 className="font-semibold">Service connections</h3>
        <p className="mt-1 text-sm text-flow-muted">
          Status is read from the backend. Secret values are never sent to this page.
        </p>
        {error && (
          <p role="alert" className="mt-4 rounded-lg border border-flow-red/30 bg-flow-red/10 p-3 text-sm text-flow-red">
            {error}
          </p>
        )}
        {loading && integrations.length === 0 ? (
          <p className="mt-4 text-sm text-flow-muted" role="status">
            Loading integration status…
          </p>
        ) : integrations.length ? (
          <div className="mt-4 grid gap-3 md:grid-cols-2">
            {integrations.map((integration) => (
              <article
                key={integration.name}
                className="min-w-0 rounded-lg border border-flow-border/60 bg-flow-bg/50 p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="font-medium">{integration.name}</h4>
                  <Badge variant={integrationVariant(integration.status)}>
                    {integration.status.replaceAll("_", " ")}
                  </Badge>
                </div>
                <p className="mt-2 break-words text-sm text-flow-muted">
                  {integration.detail}
                </p>
              </article>
            ))}
          </div>
        ) : (
          <p className="mt-4 text-sm text-flow-muted">
            No integration status is available yet.
          </p>
        )}
      </section>

      <section className="rounded-xl border border-flow-border/60 bg-flow-surface/60 p-5">
        <h3 className="font-semibold">Secret management</h3>
        <p className="mt-2 text-sm leading-6 text-flow-muted">
          API keys, Telegram credentials, and the paper-control token are managed by the backend environment, not this browser UI. This avoids collecting or storing credentials in the client. Update backend environment variables through your existing private-host workflow.
        </p>
      </section>
    </div>
  );
}

function integrationVariant(status: string): "green" | "yellow" | "red" | "gray" {
  if (status === "healthy" || status === "ok" || status === "configured") return "green";
  if (status.includes("healthy") || status === "rate_limited") return "yellow";
  if (status === "unavailable") return "red";
  return "gray";
}
