"use client";

import { useCallback, useEffect, useRef, useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type ClippingStage =
  | "rights_verification"
  | "media_processing"
  | "transcription"
  | "visual_analysis"
  | "event_detection"
  | "evidence_fusion"
  | "candidate_intelligence"
  | "editorial_selection"
  | "render"
  | "quality_check"
  | "publication";

export interface ClippingJobSummary {
  id: number;
  title: string;
  description: string | null;
  status: string;
  priority: number;
  clipping_stage: string | null;
  clipping_asset_id: number | null;
  clipping_job_id: number | null;
  clipping_render_id: number | null;
  clipping_candidate_id: number | null;
  retry_count: number;
  max_retries: number;
  next_retry_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface ClippingJobDetail extends ClippingJobSummary {
  subtasks: ClippingJobSummary[];
}

export interface ClippingCandidate {
  id: number;
  asset_id: number;
  start_ms: number;
  end_ms: number;
  title: string;
  reason: string;
  confidence: number;
  score: number | null;
  state: string;
  context_explanation: string | null;
  boundary_rationale: string | null;
  uncertainty: number | null;
}

export interface ClippingRender {
  id: number;
  candidate_id: number;
  style: string;
  output_path: string;
  status: string;
  width: number;
  height: number;
  duration_ms: number | null;
  audio_present: boolean | null;
  qa_status: string | null;
  qa_score: number | null;
  approved: boolean | null;
  approved_by: number | null;
  approved_at: string | null;
  created_at: string | null;
}

export interface ClippingCapabilities {
  total_jobs: number;
  completed_jobs: number;
  in_progress_jobs: number;
  failed_jobs: number;
  total_renders: number;
  approved_renders: number;
  pipeline_stages: string[];
}

export interface ClippingStageInfo {
  name: string;
  job_kind: string;
  description: string;
  index: number;
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  const res = await fetch(`${API_BASE}/api/flo/clipping${path}`, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`FLO Clipping API ${method} ${path} failed (${res.status}): ${text.slice(0, 300)}`);
  }
  return (await res.json()) as T;
}

export interface SubmitClippingJobRequest {
  source_path: string;
  title?: string;
  description?: string;
  priority?: number;
  rights_status?: "unknown" | "owned" | "licensed" | "authorized" | "blocked";
  rights_holder?: string;
  permission_reference?: string;
  source_type?: "recorded" | "live";
  source_url?: string;
  mime_type?: string;
  duration_ms?: number;
}

export function useClipping() {
  const [jobs, setJobs] = useState<ClippingJobSummary[]>([]);
  const [selectedJob, setSelectedJob] = useState<ClippingJobDetail | null>(null);
  const [candidates, setCandidates] = useState<ClippingCandidate[]>([]);
  const [renders, setRenders] = useState<ClippingRender[]>([]);
  const [capabilities, setCapabilities] = useState<ClippingCapabilities | null>(null);
  const [stages, setStages] = useState<ClippingStageInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const listJobs = useCallback(async () => {
    setError(null);
    try {
      const data = await call<ClippingJobSummary[]>("GET", "/jobs");
      setJobs(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const getJob = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<ClippingJobDetail>("GET", `/jobs/${id}`);
      setSelectedJob(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const getSubtasks = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<ClippingJobSummary[]>("GET", `/jobs/${id}/subtasks`);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const getCandidates = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<ClippingCandidate[]>("GET", `/jobs/${id}/candidates`);
      setCandidates(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const getRenders = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<ClippingRender[]>("GET", `/jobs/${id}/renders`);
      setRenders(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const submitJob = useCallback(async (payload: SubmitClippingJobRequest) => {
    setError(null);
    try {
      const data = await call<ClippingJobDetail>("POST", "/submit", payload);
      await listJobs();
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listJobs]);

  const cancelJob = useCallback(async (id: number, reason?: string) => {
    setError(null);
    try {
      const data = await call<ClippingJobSummary>("POST", `/jobs/${id}/cancel`, { reason });
      await listJobs();
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listJobs]);

  const retryJob = useCallback(async (id: number) => {
    setError(null);
    try {
      const data = await call<ClippingJobSummary>("POST", `/jobs/${id}/retry`);
      await listJobs();
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [listJobs]);

  const approveRender = useCallback(async (taskId: number, renderId: number, approved: boolean, approvedBy?: number) => {
    setError(null);
    try {
      const data = await call<ClippingRender>("POST", `/jobs/${taskId}/approve/${renderId}`, { approved, approved_by: approvedBy });
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const getCapabilities = useCallback(async () => {
    setError(null);
    try {
      const data = await call<ClippingCapabilities>("GET", "/capabilities");
      setCapabilities(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, [capabilities]);

  const getStages = useCallback(async () => {
    setError(null);
    try {
      const data = await call<ClippingStageInfo[]>("GET", "/stages");
      setStages(data);
      return data;
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Unknown error";
      setError(msg);
      return null;
    }
  }, []);

  const startPolling = useCallback((intervalMs = 5000) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(() => {
      listJobs().catch(() => {});
      getCapabilities().catch(() => {});
    }, intervalMs);
  }, [listJobs, getCapabilities]);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  return {
    jobs,
    selectedJob,
    candidates,
    renders,
    capabilities,
    stages,
    loading,
    error,
    listJobs,
    getJob,
    getSubtasks,
    getCandidates,
    getRenders,
    submitJob,
    cancelJob,
    retryJob,
    approveRender,
    getCapabilities,
    getStages,
    startPolling,
    stopPolling,
  };
}

function useClippingCapabilities(): [ClippingCapabilities | null, (c: ClippingCapabilities | null) => void] {
  const [capabilities, setCapabilities] = useState<ClippingCapabilities | null>(null);
  return [capabilities, setCapabilities];
}