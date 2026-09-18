import { useState, useEffect, useCallback } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface EmailUpdate {
  id: number;
  job_id?: number | null;
  message_id: string;
  thread_id?: string | null;
  sender?: string | null;
  subject?: string | null;
  received_at?: string | null;
  detected_category: string;
  proposed_status?: string | null;
  confidence?: string | null;
  rationale?: string | null;
  review_status: string;
  body_excerpt?: string | null;
  discovered_at?: string | null;
}

export interface GmailSetupStatus {
  configured: boolean;
  client_id_present: boolean;
  client_secret_present: boolean;
  refresh_token_present: boolean;
  label?: string | null;
  setup_steps: string[];
}

export interface EmailSyncResult {
  checked: number;
  suggestions_created: number;
  message: string;
}

export function useEmailUpdates() {
  const [updates, setUpdates] = useState<EmailUpdate[]>([]);
  const [setup, setSetup] = useState<GmailSetupStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [syncMsg, setSyncMsg] = useState<string | null>(null);

  const fetchUpdates = useCallback(async () => {
    try {
      setLoading(true);
      const res = await fetch(`${API_BASE}/api/email-updates/updates`);
      if (!res.ok) throw new Error("Failed to fetch email updates");
      setUpdates(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchSetup = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/api/email-updates/setup`);
      if (res.ok) setSetup(await res.json());
    } catch {
      /* best-effort */
    }
  }, []);

  useEffect(() => {
    fetchUpdates();
    fetchSetup();
  }, [fetchUpdates, fetchSetup]);

  const review = async (id: number, review_status: string) => {
    await fetch(`${API_BASE}/api/email-updates/updates/${id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ review_status }),
    });
    await fetchUpdates();
  };

  const sync = async (): Promise<EmailSyncResult> => {
    setSyncing(true);
    try {
      const res = await fetch(`${API_BASE}/api/email-updates/sync`, { method: "POST" });
      const data: EmailSyncResult = await res.json();
      setSyncMsg(data.message);
      await fetchUpdates();
      return data;
    } finally {
      setSyncing(false);
    }
  };

  const clearSyncMsg = useCallback(() => setSyncMsg(null), []);

  return { updates, setup, loading, error, syncing, syncMsg, review, sync, clearSyncMsg, refetch: fetchUpdates };
}
