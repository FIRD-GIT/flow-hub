import { useState, useEffect, useCallback } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Opportunity {
  id: number;
  company: string;
  title: string;
  url?: string | null;
  source: string;
  external_id: string;
  location?: string | null;
  department?: string | null;
  posted_at?: string | null;
  discovered_at?: string | null;
  match_reason?: string | null;
  status: "new" | "reviewing" | "saved" | "dismissed" | "converted";
  raw_description?: string | null;
}

export interface SourcesStatus {
  greenhouse_boards: string[];
  greenhouse_count: number;
  allowlist_file: string;
  allowlist_override?: string | null;
}

export interface RefreshCounters {
  fetched: number;
  inserted: number;
  skipped_existing: number;
  skipped_no_match: number;
  malformed: number;
  boards: number;
}

export function useDiscovery() {
  const [opportunities, setOpportunities] = useState<Opportunity[]>([]);
  const [sources, setSources] = useState<SourcesStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const fetchOpportunities = useCallback(async () => {
    try {
      setLoading(true);
      const res = await fetch(`${API_BASE}/api/discovery/opportunities`);
      if (!res.ok) throw new Error("Failed to fetch opportunities");
      setOpportunities(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchSources = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/discovery/sources`);
      if (res.ok) setSources(await res.json());
    } catch {
      /* sources endpoint is best-effort */
    }
  }, []);

  useEffect(() => {
    fetchOpportunities();
    fetchSources();
  }, [fetchOpportunities, fetchSources]);

  const updateStatus = async (id: number, status: string) => {
    await fetch(`${API_BASE}/api/discovery/opportunities/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status }),
    });
    await fetchOpportunities();
  };

  const convert = async (id: number) => {
    await fetch(`${API_BASE}/api/discovery/opportunities/${id}/convert`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
    });
    await fetchOpportunities();
  };

  const refresh = async (): Promise<RefreshCounters> => {
    setRefreshing(true);
    try {
      const res = await fetch(`${API_BASE}/api/discovery/refresh`, { method: "POST" });
      const data: RefreshCounters = await res.json();
      await fetchOpportunities();
      return data;
    } finally {
      setRefreshing(false);
    }
  };

  return { opportunities, sources, loading, error, refreshing, updateStatus, convert, refresh, refetch: fetchOpportunities };
}
