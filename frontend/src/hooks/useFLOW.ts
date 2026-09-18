"use client";

import { useCallback, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface FlowChatResult {
  message: string;
  intent: string;
  data: Record<string, unknown> | null;
  response: string;
  ai_summary: string | null;
  ai_status: string; // ok | not_configured | rate_limited | unavailable
}

export function useFLOW() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const sendMessage = useCallback(
    async (message: string, userId = "web"): Promise<FlowChatResult | null> => {
      setLoading(true);
      setError(null);
      try {
        const res = await fetch(`${API_BASE}/api/flow/chat`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message, user_id: userId }),
        });
        if (!res.ok) throw new Error(`FLOW chat failed (${res.status})`);
        const data: FlowChatResult = await res.json();
        return data;
      } catch (e) {
        setError(e instanceof Error ? e.message : "Unknown error");
        return null;
      } finally {
        setLoading(false);
      }
    },
    []
  );

  return { sendMessage, loading, error };
}
