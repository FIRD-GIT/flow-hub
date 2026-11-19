/**
 * FLO Clipping Types
 * Frontend types for FLO clipping integration.
 */

// Job submission payload
export interface ClippingJobPayload {
  source_path: string;
  title?: string | null;
  description?: string | null;
  priority?: number;
  rights_status?: string;
  rights_holder?: string | null;
  permission_reference?: string | null;
  source_type?: string;
  source_url?: string | null;
  mime_type?: string | null;
  duration_ms?: number | null;
}

// Job status response
export interface ClippingJobStatus {
  id: number;
  title: string;
  description: string | null;
  status: string;
  priority: number;
  clipping_stage?: string | null;
  clipping_asset_id?: number | null;
  clipping_job_id?: number | null;
  clipping_render_id?: number | null;
  clipping_candidate_id?: number | null;
  retry_count?: number;
  max_retries?: number;
  next_retry_at?: string | null;
  created_at: string;
  updated_at: string;
}

// Job list item
export interface ClippingJobItem extends ClippingJobStatus {
  subtasks?: Record<string, any>[];
}

// Job details with subtasks
export interface ClippingJobDetail extends ClippingJobStatus {
  subtasks?: ClippingJobItem[];
}

// Candidate response
export interface ClippingCandidate {
  id: number;
  asset_id: number;
  start_ms: number;
  end_ms: number;
  title: string;
  reason: string;
  confidence: number;
  score: number;
  state: string;
  context_explanation?: string | null;
  boundary_rationale?: string | null;
  uncertainty?: number | null;
}

// Render output response
export interface ClippingRender {
  id: number;
  candidate_id: number;
  style: string;
  output_path: string;
  status: string;
  width: number;
  height: number;
  duration_ms: number;
  audio_present: boolean;
  qa_status: string;
  qa_score?: number | null;
  approved: boolean;
  approved_by?: number | null;
  approved_at?: string | null;
  created_at: string;
  updated_at: string;
}
