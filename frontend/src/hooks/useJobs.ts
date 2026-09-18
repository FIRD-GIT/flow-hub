import { useState, useEffect, useCallback } from "react";
import { Job, JobFollowUp, JobSummary, EmailScanResult } from "@/types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export function useJobs() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [followUps, setFollowUps] = useState<JobFollowUp[]>([]);
  const [summary, setSummary] = useState<JobSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [scanResult, setScanResult] = useState<EmailScanResult | null>(null);
  const [scanLoading, setScanLoading] = useState(false);

  const fetchJobs = useCallback(async () => {
    try {
      setLoading(true);
      const [jobsResponse, followUpsResponse] = await Promise.all([
        fetch(`${API_BASE}/api/jobs`),
        fetch(`${API_BASE}/api/jobs/follow-ups`),
      ]);
      if (!jobsResponse.ok || !followUpsResponse.ok) throw new Error("Failed to fetch applications");
      const data = await jobsResponse.json();
      const followUpData = await followUpsResponse.json();
      setJobs(data);
      setFollowUps(followUpData.items || []);
      const summaryResponse = await fetch(`${API_BASE}/api/jobs/summary`);
      if (summaryResponse.ok) setSummary(await summaryResponse.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchJobs();
  }, [fetchJobs]);

  const addJob = async (job: Record<string, unknown>) => {
    const res = await fetch(`${API_BASE}/api/jobs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(job),
    });
    if (res.ok) fetchJobs();
  };

  const updateJob = async (id: number, updates: Record<string, unknown>) => {
    const res = await fetch(`${API_BASE}/api/jobs/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
    if (res.ok) fetchJobs();
  };

  const deleteJob = async (id: number) => {
    const res = await fetch(`${API_BASE}/api/jobs/${id}`, {
      method: "DELETE",
    });
    if (res.ok) fetchJobs();
  };

  const scanEmails = async () => {
    setScanLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/jobs/scan-emails`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || "Failed to scan inbox");
      }
      const data = await res.json();
      setScanResult(data);
      await fetchJobs();
      return data;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unknown error");
      throw e;
    } finally {
      setScanLoading(false);
    }
  };

  return {
    jobs,
    followUps,
    summary,
    loading,
    error,
    scanResult,
    scanLoading,
    addJob,
    updateJob,
    deleteJob,
    scanEmails,
    refetch: fetchJobs,
  };
}