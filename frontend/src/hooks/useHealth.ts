import { useState, useEffect, useCallback } from "react";
import { API_BASE } from "@/lib/api-base";
import { HealthCheck } from "@/types";

export function useHealth() {
  const [healthChecks, setHealthChecks] = useState<HealthCheck[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHealth = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const res = await fetch(`${API_BASE}/api/health/`);
      if (!res.ok) throw new Error("Failed to fetch health checks");
      const data = await res.json();
      setHealthChecks(data);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHealth();
    const interval = setInterval(fetchHealth, 60000); // Refresh every minute
    return () => clearInterval(interval);
  }, [fetchHealth]);

  return { healthChecks, loading, error, refetch: fetchHealth };
}