"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { Clapperboard, Plus, ShieldCheck } from "lucide-react";
import api from "@/lib/api";

type Asset = {
  id: number;
  source_path: string;
  source_type?: string;
  source_url?: string | null;
  duration_ms?: number | null;
  status: string;
};

type Candidate = {
  id: number;
  asset_id: number;
  start_ms: number;
  end_ms: number;
  title: string;
  reason: string;
  confidence?: number | null;
  state: string;
  score?: number | null;
  score_reasons?: string | null;
};

type Evidence = {
  id: number;
  candidate_id: number;
  start_ms: number;
  end_ms: number;
  source: string;
  label: string;
  analysis_version: string;
};

type TranscriptSegment = {
  id: number;
  asset_id: number;
  start_ms: number;
  end_ms: number;
  text: string;
  provider: string;
  provider_version: string;
  completeness: string;
};

type AnalysisJob = {
  id: number;
  asset_id: number;
  kind: string;
  idempotency_key: string;
  status: string;
  checkpoint: string;
  attempts: number;
  error_message?: string | null;
};

type VisualSignal = {
  id: number;
  asset_id: number;
  timestamp_ms: number;
  activity_score: number;
  scene_change_score: number;
  method: string;
};

type GameplayEvent = {
  id: number;
  asset_id: number;
  start_ms: number;
  end_ms: number;
  category: string;
  confidence: number;
  uncertainty?: string | null;
};

type CandidateRelation = {
  id: number;
  candidate_a_id: number;
  candidate_b_id: number;
  relation_type: string;
  similarity: number;
  reasons: string;
};

type RenderOutput = {
  id: number;
  candidate_id: number;
  output_path: string;
  width: number;
  height: number;
  duration_ms: number;
  audio_present: boolean;
  status: string;
  render_seconds?: number | null;
};

type CapabilityStatus = {
  transcription_provider: string;
  external_provider_enabled: boolean;
  monthly_budget_usd: number;
  live_stream_enabled: boolean;
  publish_enabled: boolean;
  publish_status: string;
};

export default function ClippingPage() {
  const [assets, setAssets] = useState<Asset[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [evidence, setEvidence] = useState<Evidence[]>([]);
  const [transcripts, setTranscripts] = useState<TranscriptSegment[]>([]);
  const [jobs, setJobs] = useState<AnalysisJob[]>([]);
  const [visualSignals, setVisualSignals] = useState<VisualSignal[]>([]);
  const [events, setEvents] = useState<GameplayEvent[]>([]);
  const [relations, setRelations] = useState<CandidateRelation[]>([]);
  const [renders, setRenders] = useState<RenderOutput[]>([]);
  const [capabilities, setCapabilities] = useState<CapabilityStatus | null>(null);
  const [sourcePath, setSourcePath] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [durationMs, setDurationMs] = useState("");
  const [rightsStatus, setRightsStatus] = useState("unknown");
  const [rightsHolder, setRightsHolder] = useState("");
  const [permissionReference, setPermissionReference] = useState("");
  const [sourceType, setSourceType] = useState("recorded");
  const [selectedAssetId, setSelectedAssetId] = useState("");
  const [candidateTitle, setCandidateTitle] = useState("");
  const [candidateReason, setCandidateReason] = useState("");
  const [candidateStart, setCandidateStart] = useState("");
  const [candidateEnd, setCandidateEnd] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    const [assetResponse, candidateResponse, evidenceResponse, transcriptResponse, jobResponse, visualResponse, eventResponse, relationResponse, renderResponse, capabilityResponse] = await Promise.all([
      api.get<Asset[]>("/api/clipping/assets"),
      api.get<Candidate[]>("/api/clipping/candidates"),
      api.get<Evidence[]>("/api/clipping/evidence"),
      api.get<TranscriptSegment[]>("/api/clipping/transcript-segments"),
      api.get<AnalysisJob[]>("/api/clipping/jobs"),
      api.get<VisualSignal[]>("/api/clipping/visual-signals"),
      api.get<GameplayEvent[]>("/api/clipping/events"),
      api.get<CandidateRelation[]>("/api/clipping/candidate-relations"),
      api.get<RenderOutput[]>("/api/clipping/render-outputs"),
      api.get<CapabilityStatus>("/api/clipping/capabilities"),
    ]);
    setAssets(assetResponse.data);
    setCandidates(candidateResponse.data);
    setEvidence(evidenceResponse.data);
    setTranscripts(transcriptResponse.data);
    setJobs(jobResponse.data);
    setVisualSignals(visualResponse.data);
    setEvents(eventResponse.data);
    setRelations(relationResponse.data);
    setRenders(renderResponse.data);
    setCapabilities(capabilityResponse.data);
    if (!selectedAssetId && assetResponse.data[0]) {
      setSelectedAssetId(String(assetResponse.data[0].id));
    }
  }, [selectedAssetId]);

  useEffect(() => {
    load().catch(() => setError("Unable to load clipping data."));
  }, [load]);

  const registerAsset = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.post("/api/clipping/assets", {
        source_path: sourcePath,
        duration_ms: durationMs ? Number(durationMs) : undefined,
        source_type: sourceType,
        source_url: sourceType === "live" ? sourceUrl || undefined : undefined,
        rights_status: rightsStatus,
        rights_holder: rightsHolder || undefined,
        permission_reference: permissionReference || undefined,
      });
      setSourcePath("");
      setDurationMs("");
      setRightsHolder("");
      setPermissionReference("");
      setRightsStatus("unknown");
      setSourceType("recorded");
      await load();
    } catch {
      setError("Unable to register this local media asset.");
    }
  };

  const review = async (id: number, state: "reviewed" | "rejected") => {
    try {
      await api.patch(`/api/clipping/candidates/${id}/review`, { state });
      await load();
    } catch {
      setError("Unable to update candidate review state.");
    }
  };

  const createCandidate = async (event: FormEvent) => {
    event.preventDefault();
    setError("");
    try {
      await api.post("/api/clipping/candidates", {
        asset_id: Number(selectedAssetId),
        start_ms: Number(candidateStart),
        end_ms: Number(candidateEnd),
        title: candidateTitle,
        reason: candidateReason,
      });
      setCandidateTitle("");
      setCandidateReason("");
      setCandidateStart("");
      setCandidateEnd("");
      await load();
    } catch {
      setError("Unable to create this candidate. Check the asset and time range.");
    }
  };

  const captureLive = async (assetId: number) => {
    setError("");
    try {
      const job = await api.post<AnalysisJob>("/api/clipping/jobs", {
        asset_id: assetId,
        kind: "live_stream_capture",
        idempotency_key: `live-capture-${assetId}`,
      });
      await api.post(`/api/clipping/jobs/${job.data.id}/run`);
      await load();
    } catch {
      setError("Live capture failed. Inspect the processing job for its checkpoint and retry.");
      await load().catch(() => undefined);
    }
  };

  const processAsset = async (assetId: number) => {
    setError("");
    try {
      const key = `local-vod-${assetId}`;
      const job = await api.post<AnalysisJob>("/api/clipping/jobs", {
        asset_id: assetId,
        kind: "local_vod_processing",
        idempotency_key: key,
      });
      await api.post(`/api/clipping/jobs/${job.data.id}/run`);
      await load();
    } catch {
      setError("Local processing failed. Inspect the job status for the checkpoint and retry.");
      await load().catch(() => undefined);
    }
  };

  const analyzeVisuals = async (assetId: number) => {
    setError("");
    try {
      const job = await api.post<AnalysisJob>("/api/clipping/jobs", {
        asset_id: assetId,
        kind: "visual_analysis",
        idempotency_key: `visual-${assetId}`,
      });
      await api.post(`/api/clipping/jobs/${job.data.id}/run`);
      await load();
    } catch {
      setError("Visual analysis failed. Inspect the job status for the checkpoint and retry.");
      await load().catch(() => undefined);
    }
  };

  const detectEvents = async (assetId: number) => {
    setError("");
    try {
      const job = await api.post<AnalysisJob>("/api/clipping/jobs", {
        asset_id: assetId,
        kind: "event_detection",
        idempotency_key: `events-${assetId}`,
      });
      await api.post(`/api/clipping/jobs/${job.data.id}/run`);
      await load();
    } catch {
      setError("Event detection failed. Inspect the job status for the checkpoint and retry.");
      await load().catch(() => undefined);
    }
  };

  const compareCandidate = async (candidateId: number, preference: string) => {
    try {
      await api.post("/api/clipping/candidate-comparisons", {
        comparison_id: "default-review",
        candidate_id: candidateId,
        preference,
        reason: "Owner review from clipping queue",
      });
      await load();
    } catch {
      setError("Unable to record comparative review.");
    }
  };

  const renderCandidate = async (candidateId: number, style: "story" | "fast" | "cinematic") => {
    setError("");
    try {
      const job = await api.post<AnalysisJob>(`/api/clipping/candidates/${candidateId}/render`, null, { params: { style } });
      await api.post(`/api/clipping/jobs/${job.data.id}/run`);
      await load();
    } catch {
      setError("Rendering failed. Inspect the processing job for its checkpoint and retry.");
      await load().catch(() => undefined);
    }
  };

  const publishCandidate = async (candidateId: number, platform: "youtube" | "tiktok") => {
    const output = renders.find((item) => item.candidate_id === candidateId);
    if (!output) {
      setError("A completed render is required before publishing.");
      return;
    }
    try {
      const prepared = await api.post<{ id: number }>("/api/clipping/publication-requests", {
        render_output_id: output.id,
        platform,
        title: candidates.find((item) => item.id === candidateId)?.title,
        description: "Published from FLOW Hub clipping workspace",
      });
      await api.post(`/api/clipping/publication-requests/${prepared.data.id}/publish`);
      await load();
      setError("");
    } catch {
      setError(`Unable to publish to ${platform}. Inspect publication job status.`);
      await load().catch(() => undefined);
    }
  };

  return (
    <div className="min-h-screen">
      <header className="mb-8">
        <div className="flex items-center gap-3">
          <Clapperboard className="h-8 w-8 text-flow-navy-4" />
          <h1 className="text-display-lg text-flow-text">Clipping workspace</h1>
        </div>
        <p className="text-body-md text-flow-muted mt-2">
          Local and live media capture, human-reviewed clip candidates, rendering, and direct publication.
        </p>
      </header>

      {capabilities && (
        <div className="mb-6 grid gap-3 rounded-2xl border border-white/10 bg-white/[0.03] p-4 sm:grid-cols-4">
          <p className="text-xs text-flow-muted">Provider: <span className="text-flow-text">{capabilities.transcription_provider}</span></p>
          <p className="text-xs text-flow-muted">Monthly budget: <span className="text-flow-text">${capabilities.monthly_budget_usd.toFixed(2)}</span></p>
          <p className="text-xs text-flow-muted">Live: <span className="text-flow-text">{capabilities.live_stream_enabled ? "enabled" : "disabled"}</span></p>
          <p className="text-xs text-flow-muted">Publishing: <span className="text-flow-text">{capabilities.publish_status}</span></p>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.4fr)]">
        <section className="bg-white/[0.03] border border-white/10 rounded-2xl p-6">
          <div className="flex items-center gap-2 mb-4">
            <Plus className="h-5 w-5 text-flow-green" />
            <h2 className="text-lg font-semibold">Register local media</h2>
          </div>
          <form onSubmit={registerAsset} className="space-y-4">
            <label className="block text-sm text-flow-muted">
              Source path
              <input
                required
                value={sourcePath}
                onChange={(event) => setSourcePath(event.target.value)}
                placeholder="/media/gta6/session-01.mp4"
                className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text"
              />
            </label>
            {sourceType === "live" && (
              <label className="block text-sm text-flow-muted">
                Live stream URL
                <input
                  required
                  type="url"
                  value={sourceUrl}
                  onChange={(event) => setSourceUrl(event.target.value)}
                  placeholder="https://twitch.tv/channel"
                  className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text"
                />
              </label>
            )}
            <label className="block text-sm text-flow-muted">
              Duration (milliseconds, optional)
              <input
                type="number"
                min="1"
                value={durationMs}
                onChange={(event) => setDurationMs(event.target.value)}
                className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text"
              />
            </label>
            <div className="grid grid-cols-2 gap-3">
              <label className="text-sm text-flow-muted">
                Source type
                <select value={sourceType} onChange={(event) => setSourceType(event.target.value)} className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text">
                  <option value="recorded">Recorded VOD</option>
                  <option value="live">Live source</option>
                </select>
              </label>
              <label className="text-sm text-flow-muted">
                Rights status
                <select value={rightsStatus} onChange={(event) => setRightsStatus(event.target.value)} className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text">
                  <option value="unknown">Unknown</option>
                  <option value="owned">Owned</option>
                  <option value="licensed">Licensed</option>
                  <option value="authorized">Authorized</option>
                  <option value="blocked">Blocked</option>
                </select>
              </label>
            </div>
            <input value={rightsHolder} onChange={(event) => setRightsHolder(event.target.value)} placeholder="Rights holder" className="w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
            <input value={permissionReference} onChange={(event) => setPermissionReference(event.target.value)} placeholder="Permission reference" className="w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
            <button className="rounded-lg bg-blue-500/20 border border-blue-400/30 px-4 py-2 text-sm text-blue-200">
              Register asset
            </button>
          </form>
          <div className="mt-6 space-y-2">
            {assets.map((asset) => (
              <div key={asset.id} className="rounded-lg bg-black/20 p-3 text-sm">
                <p className="text-flow-text break-all">{asset.source_path}</p>
                <p className="text-flow-muted mt-1">
                  {asset.duration_ms ? `${Math.round(asset.duration_ms / 1000)}s` : "Duration unknown"} · {asset.status}
                </p>
                <button onClick={() => processAsset(asset.id)} className="mt-3 rounded-md bg-blue-500/15 px-3 py-2 text-xs text-blue-200">
                  Process locally
                </button>
                {asset.source_type === "live" && (
                  <button onClick={() => captureLive(asset.id)} className="mt-3 ml-2 rounded-md bg-emerald-500/15 px-3 py-2 text-xs text-emerald-200">
                    Capture live
                  </button>
                )}
                <button onClick={() => analyzeVisuals(asset.id)} className="mt-3 ml-2 rounded-md bg-purple-500/15 px-3 py-2 text-xs text-purple-200">
                  Analyze visuals
                </button>
                <button onClick={() => detectEvents(asset.id)} className="mt-3 ml-2 rounded-md bg-amber-500/15 px-3 py-2 text-xs text-amber-200">
                  Detect events
                </button>
              </div>
            ))}
          </div>
          <form onSubmit={createCandidate} className="mt-6 border-t border-white/10 pt-5 space-y-4">
            <h3 className="font-semibold text-flow-text">Create candidate</h3>
            <label className="block text-sm text-flow-muted">
              Source asset
              <select
                required
                value={selectedAssetId}
                onChange={(event) => setSelectedAssetId(event.target.value)}
                className="mt-2 w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text"
              >
                <option value="">Select an asset</option>
                {assets.map((asset) => (
                  <option key={asset.id} value={asset.id}>{asset.source_path}</option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-3">
              <input required type="number" min="0" placeholder="Start ms" value={candidateStart} onChange={(event) => setCandidateStart(event.target.value)} className="rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
              <input required type="number" min="1" placeholder="End ms" value={candidateEnd} onChange={(event) => setCandidateEnd(event.target.value)} className="rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
            </div>
            <input required placeholder="Candidate title" value={candidateTitle} onChange={(event) => setCandidateTitle(event.target.value)} className="w-full rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
            <textarea required placeholder="Why is this moment worth reviewing?" value={candidateReason} onChange={(event) => setCandidateReason(event.target.value)} className="w-full min-h-20 rounded-lg bg-black/20 border border-white/10 px-3 py-2 text-flow-text" />
            <button className="rounded-lg bg-flow-green/15 border border-flow-green/30 px-4 py-2 text-sm text-flow-green">Create candidate</button>
          </form>
        </section>

        <section className="bg-white/[0.03] border border-white/10 rounded-2xl p-6">
          <div className="flex items-center gap-2 mb-4">
            <ShieldCheck className="h-5 w-5 text-flow-green" />
            <h2 className="text-lg font-semibold">Review queue</h2>
          </div>
          {error && <p className="mb-4 text-sm text-red-300">{error}</p>}
          <div className="space-y-3">
            {candidates.length === 0 && (
              <p className="text-sm text-flow-muted">No clip candidates registered yet.</p>
            )}
            {candidates.map((candidate) => (
              <article key={candidate.id} className="rounded-xl bg-black/20 border border-white/10 p-4">
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <h3 className="font-semibold text-flow-text">{candidate.title}</h3>
                    <p className="text-sm text-flow-muted mt-1">{candidate.reason}</p>
                  </div>
                  <span className="text-xs uppercase tracking-wide text-flow-muted">{candidate.state}</span>
                </div>
                <p className="text-xs text-flow-muted mt-3">
                  Asset {candidate.asset_id} · {candidate.start_ms}–{candidate.end_ms}ms
                </p>
                {candidate.score != null && (
                  <p className="text-xs text-flow-muted mt-1">
                    Score {candidate.score.toFixed(2)} · {candidate.score_reasons}
                  </p>
                )}
                {candidate.state === "draft" && (
                  <div className="flex gap-2 mt-4">
                    <button onClick={() => review(candidate.id, "reviewed")} className="text-xs rounded-md bg-flow-green/15 px-3 py-2 text-flow-green">
                      Mark reviewed
                    </button>
                    <button onClick={() => review(candidate.id, "rejected")} className="text-xs rounded-md bg-red-500/15 px-3 py-2 text-red-300">
                      Reject
                    </button>
                  </div>
                )}
                <div className="flex gap-2 mt-3">
                  <button onClick={() => compareCandidate(candidate.id, "strongest")} className="text-xs rounded-md bg-blue-500/15 px-3 py-2 text-blue-200">
                    Mark strongest
                  </button>
                  <button onClick={() => compareCandidate(candidate.id, "reject")} className="text-xs rounded-md bg-red-500/10 px-3 py-2 text-red-200">
                    Reject in comparison
                  </button>
                </div>
                <div className="flex flex-wrap gap-2 mt-3">
                  {(["story", "fast", "cinematic"] as const).map((style) => (
                    <button key={style} onClick={() => renderCandidate(candidate.id, style)} className="rounded-md bg-cyan-500/15 px-3 py-2 text-xs text-cyan-200">
                      Render {style}
                    </button>
                  ))}
                </div>
                {renders.filter((item) => item.candidate_id === candidate.id && item.status === "completed").map((render) => (
                  <video key={render.id} controls className="mt-3 w-full rounded-lg" src={`${api.defaults.baseURL}/api/clipping/render-outputs/${render.id}/file`} />
                ))}
                {renders.some((item) => item.candidate_id === candidate.id && item.status === "completed") && (
                  <div className="mt-3 flex gap-2">
                    <button onClick={() => publishCandidate(candidate.id, "youtube")} className="rounded-md bg-red-500/15 px-3 py-2 text-xs text-red-200">
                      Publish to YouTube
                    </button>
                    <button onClick={() => publishCandidate(candidate.id, "tiktok")} className="rounded-md bg-sky-500/15 px-3 py-2 text-xs text-sky-200">
                      Publish to TikTok
                    </button>
                  </div>
                )}
                <div className="mt-4 border-t border-white/10 pt-3">
                  <p className="text-xs uppercase tracking-wide text-flow-muted">Evidence</p>
                  {evidence.filter((item) => item.candidate_id === candidate.id).map((item) => (
                    <p key={item.id} className="text-xs text-flow-muted mt-1">
                      {item.label} · {item.start_ms}–{item.end_ms}ms · {item.analysis_version}
                    </p>
                  ))}
                  {evidence.filter((item) => item.candidate_id === candidate.id).length === 0 && (
                    <p className="text-xs text-flow-muted mt-1">No evidence segments yet.</p>
                  )}
                </div>
              </article>
            ))}
          </div>
          <div className="mt-6 border-t border-white/10 pt-5">
            <h3 className="font-semibold text-flow-text">Related candidates</h3>
            <div className="mt-3 space-y-2">
              {relations.length === 0 && <p className="text-sm text-flow-muted">No duplicate or related-candidate relationships yet.</p>}
              {relations.map((relation) => (
                <p key={relation.id} className="text-xs text-flow-muted">
                  Candidate {relation.candidate_a_id} ↔ {relation.candidate_b_id} · {relation.relation_type} · {relation.similarity.toFixed(2)} · {relation.reasons}
                </p>
              ))}
            </div>
          </div>
          <div className="mt-6 border-t border-white/10 pt-5">
            <h3 className="font-semibold text-flow-text">Processing jobs</h3>
            <div className="mt-3 space-y-2">
              {jobs.length === 0 && <p className="text-sm text-flow-muted">No processing jobs yet.</p>}
              {jobs.map((job) => (
                <div key={job.id} className="rounded-lg bg-black/20 p-3 text-sm">
                  <div className="flex items-center justify-between gap-3">
                    <span className="text-flow-text">Asset {job.asset_id} · {job.kind}</span>
                    <span className="text-xs uppercase text-flow-muted">{job.status}</span>
                  </div>
                  <p className="text-xs text-flow-muted mt-1">
                    Checkpoint: {job.checkpoint} · Attempts: {job.attempts}
                  </p>
                  {job.error_message && <p className="text-xs text-red-300 mt-1">{job.error_message}</p>}
                </div>
              ))}
            </div>
          </div>
          <div className="mt-6 border-t border-white/10 pt-5">
            <h3 className="font-semibold text-flow-text">Detected events</h3>
            <div className="mt-3 space-y-2">
              {events.length === 0 && <p className="text-sm text-flow-muted">No event records yet.</p>}
              {events.map((event) => (
                <div key={event.id} className="rounded-lg bg-black/20 p-3 text-xs text-flow-muted">
                  {event.category} · {event.start_ms}–{event.end_ms}ms · confidence {event.confidence.toFixed(2)}
                  <p className="mt-1 text-amber-200">{event.uncertainty}</p>
                </div>
              ))}
            </div>
          </div>
          <div className="mt-6 border-t border-white/10 pt-5">
            <h3 className="font-semibold text-flow-text">Visual signals</h3>
            <div className="mt-3 space-y-2">
              {visualSignals.length === 0 && <p className="text-sm text-flow-muted">No visual analysis signals yet.</p>}
              {visualSignals.slice(0, 12).map((signal) => (
                <div key={signal.id} className="rounded-lg bg-black/20 p-3 text-xs text-flow-muted">
                  {signal.timestamp_ms}ms · activity {signal.activity_score.toFixed(2)} · scene change {signal.scene_change_score.toFixed(2)}
                </div>
              ))}
            </div>
          </div>
          <div className="mt-6 border-t border-white/10 pt-5">
            <h3 className="font-semibold text-flow-text">Transcript segments</h3>
            <div className="mt-3 space-y-2">
              {transcripts.length === 0 && <p className="text-sm text-flow-muted">No transcript segments yet.</p>}
              {transcripts.map((segment) => (
                <div key={segment.id} className="rounded-lg bg-black/20 p-3 text-sm">
                  <p className="text-flow-text">{segment.text}</p>
                  <p className="text-xs text-flow-muted mt-1">
                    Asset {segment.asset_id} · {segment.start_ms}–{segment.end_ms}ms · {segment.provider} {segment.provider_version} · {segment.completeness}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </div>
    </div>
  );
}
