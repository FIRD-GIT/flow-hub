# Implementation Snapshot

## Authoritative Repository

**Primary worktree**: `/Users/firdab/.copilot/copilot-worktrees/flow-hub/fird-git-fuzzy-barnacle`
- Branch: `fird-git-flo-orchestration`
- HEAD commit: `c23a716` — "feat: add FLO orchestration layer with departments, tasks, and delegation"
- Git remote: origin `https://github.com/FIRD-GIT/flow-hub` (primary)
- Separate reference worktree: `/Users/firdab/.copilot/copilot-worktrees/flow-hub/fird-git-didactic-happiness` on branch `fird-git-documentation-foundation`, HEAD `5e057cf`

## Repository Identity Confirmation

The primary worktree `fird-git-fuzzy-barnacle` is the authoritative repository for FLOW HUB development. The "didactic-happiness" worktree contains the original clipping implementation reference, but all integration work has been merged into the primary baseline.

**Key evidence**:
- Shared ancestor between worktrees: `52d4c4b` — "Freeze C2 spec v0.1 and runner"
- Clipping merged into primary baseline via commit `e6e19cc` — "feat: integrate clipping implementation into primary baseline"
- All modifications below are in the primary worktree only

## Migration 022 — `022_flo_clipping_integration.py`

**Applied**: Head of SQLite schema for the primary worktree.

**Content**:
```python
"""FLO × clipping integration migration.

- Add clipping correlation columns to Task, AnalysisJob, RenderOutput models
- Align approved_by type Integer in both model and migration
- Add department head wiring for clipping department
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "022_flo_clipping_integration"
down_revision = "021_flo_orchestration"
branch_labels = None
depends_on = None

def upgrade() -> None:
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.add_column(sa.Column("clipping_job_id", sa.Integer(), nullable=True, index=True))
        batch_op.add_column(sa.Column("clipping_render_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("clipping_stage", sa.String(50), nullable=True))
        batch_op.add_column(sa.Column("clipping_asset_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("clipping_candidate_id", sa.Integer(), nullable=True))

    with op.batch_alter_table("analysis_job", schema=None) as batch_op:
        batch_op.add_column(sa.Column("clipping_stage", sa.String(50), nullable=True))

    with op.batch_alter_table("render_output", schema=None) as batch_op:
        batch_op.add_column(sa.Column("approved_by", sa.Integer(), nullable=True))

def downgrade() -> None:
    with op.batch_alter_table("render_output", schema=None) as batch_op:
        batch_op.drop_column("approved_by")
    with op.batch_alter_table("analysis_job", schema=None) as batch_op:
        batch_op.drop_column("clipping_stage")
    with op.batch_alter_table("task", schema=None) as batch_op:
        batch_op.drop_column("clipping_candidate_id")
        batch_op.drop_column("clipping_asset_id")
        batch_op.drop_column("clipping_stage")
        batch_op.drop_column("clipping_render_id")
        batch_op.drop_column("clipping_job_id")
```

## Aligned Model / Migration Types

| Column | Model Type | Migration Type | Status |
|--------|-----------|---------------|--------|
| `render_output.approved_by` | `Integer`, nullable=True | `Integer`, nullable=True | ✅ Aligned |
| `task.clipping_job_id` | `Integer`, nullable=True, index=True | `Integer`, nullable=True, index=True | ✅ Aligned |
| `task.clipping_render_id` | `Integer`, nullable=True | `Integer`, nullable=True | ✅ Aligned |
| `task.clipping_stage` | `String(50)`, nullable=True | `String(50)`, nullable=True | ✅ Aligned |
| `task.clipping_asset_id` | `Integer`, nullable=True | `Integer`, nullable=True | ✅ Aligned |
| `task.clipping_candidate_id` | `Integer`, nullable=True | `Integer`, nullable=True | ✅ Aligned |
| `analysis_job.clipping_stage` | `String(50)`, nullable=True | `String(50)`, nullable=True | ✅ Aligned |

**Defect fixed**: Initial migration 022 had `approved_by` as `String(255)`. Changed to `Integer()` to match `render_output.py` model definition (`approved_by = Column(Integer, nullable=True)`). See `backend/alembic/versions/022_flo_clipping_integration.py`.

## Backend Modules

| File | Purpose |
|------|---------|
| `backend/app/services/clipping_orchestrator.py` | Core orchestration service; submit(), process_next_stage(), get_job_status(); maps FLO task lifecycle to 10 clipping pipeline stages |
| `backend/app/services/flo_delegation.py` | Primary FLO→clipping delegation mechanism; get_flo(), get_department_head(), route_task(), create_task() |
| `backend/app/routers/flo_clipping.py` | API endpoints at `/api/flo/clipping/*`; submitted, process_next_stage, get_job_status |
| `backend/app/tasks/clipping_tasks.py` | Stage processing: media_ingestion → visual_analysis → event_detection → evidence_fusion → candidate_intelligence → render_story → render_fast → render_cinematic → quality_check → publication_prep |
| `backend/app/tasks/scheduler.py` | APScheduler jobs: process_pending_clipping_jobs (2min), retry_failed_clipping_jobs (5min), check_stalled_clipping_jobs (10min) |
| `backend/app/services/media_processing.py` | PyAV-based media processing; `_decode_audio_mono16k()` helper that bypasses `metadata_errors` kwarg incompatibility |
| `backend/app/analysis.py` | `run_local_vod_processing()` calls `transcribe_local()` at line 104 |
| `backend/app/models/render_output.py` | Model with `approved_by = Column(Integer, nullable=True)` |
| `backend/app/models/task.py` | Task model with `clipping_asset_id` and `clipping_stage` columns |
| `backend/app/models/analysis_job.py` | AnalysisJob model with `clipping_stage` column |
| `backend/app/models/department.py` | Department model with `head_agent_id`; seeded with clipping dept head |
| `backend/app/models/migration 018_render_outputs.py` | Migration for render_outputs table; head of SQLite schema chain |

## Frontend Components and Routes

| File | Purpose |
|------|---------|
| `frontend/src/app/flow-command-centre/page.tsx` | Command Centre UI; shows job status, stage progress, candidates, renders, QA results, approve/cancel |
| `frontend/src/app/clipping/page.tsx` | Clipping dashboard; shows generated clips, captions, editorial treatments |
| `frontend/src/hooks/useClipping.ts` | Clipping hooks; fixed all `call<T>("GET", ...)` invocations with `"GET"` method arg |
| `frontend/src/hooks/useFlo.ts` | FLO connection hook; FLO task lifecycle integration |
| `frontend/src/types/clipping.ts` | TypeScript interfaces (rewritten from Python-style that broke Next.js build) |
| `frontend/src/components/layout/AppShell.tsx` | Updated to include Clipping nav link |
| `frontend/src/components/layout/Sidebar.tsx` | Updated to include Clipping nav link |
| `frontend/src/app/page.tsx` | Main landing page |
| `frontend/src/lib/api.ts` | API base: `http://localhost:8000` (dev) or `NEXT_PUBLIC_API_URL` |
| `frontend/src/lib/constants.ts` | Exports `API_BASE` constant |

## CLIPPING_PIPELINE Stages (10-stage pipeline)

```
1. media_ingestion       — VOD upload, metadata extraction
2. validation            — Format/codec validation
3. audio_extraction      — PyAV audio decode to 16kHz mono float32
4. transcription         — Whisper-based caption generation
5. visual_analysis       — Frame analysis, scene detection
6. event_detection       — Moment identification
7. evidence_fusion       — Multimodal evidence consolidation
8. candidate_intelligence — Candidate ranking & selection
9. render_story          — Story editorial treatment
10. render_fast          — Fast editorial treatment
11. render_cinematic     — Cinematic editorial treatment
12. quality_check         — Render quality validation
13. publication_prep      — Publication preparation
```

## Pipeline Stage Details

### Stage 1 — media_ingestion
- **Input**: Uploaded video file
- **Process**: VOD upload → metadata extraction via `inspect_media()`
- **Output**: `sha256`, `size_bytes`, `mime_type`, `duration_ms`, `container`, `audio_codec`, `video_codec`

### Stage 4 — transcription
- **Input**: Audio extracted from video
- **Process**: PyAV manual decode → numpy array → Whisper model
- **Output**: Captions (SRT/VTT format)
- **Fix**: `_decode_audio_mono16k()` in `media_processing.py` bypasses PyAV 19.0.2 `metadata_errors` kwarg incompatibility

### Stages 9–11 — Editorial Treatments
- **render_story**: Story-based clip composition with narrative arc
- **render_fast**: Fast-paced clip emphasizing momentum
- **render_cinematic**: Cinematic-grade clip with visual styling

### Stage 12 — quality_check
- **Process**: Resolution, bitrate, A/V sync validation
- **Output**: Quality score; publish eligibility

### Stage 13 — publication_prep
- **Process**: Final packaging, metadata injection
- **Gate**: `CLIPPING_PUBLISH_ENABLED=false` — external publication requires explicit owner approval via `POST /jobs/{id}/approve/{render_id}`

## Configuration

| Key | Default | Description |
|-----|---------|-------------|
| `CLIPPING_OUTPUT_DIR` | `/tmp/flowhub-renders` | Persistent render output directory |
| `CLIPPING_WHISPER_MODEL` | `base` | Whisper model name for transcription |
| `CLIPPING_LIVE_STREAM_ENABLED` | `false` | Live stream processing flag |
| `CLIPPING_PUBLISH_ENABLED` | `false` | **External publication gated by owner approval** |

## End-to-End Test Run

```
Command: cd /Users/firdab/.copilot/copilot-worktrees/flow-hub/fird-git-fuzzy-barnacle/backend && python3 -m pytest tests/ -q
Result: 163 passed, 6 pre-existing trading-system failures (unrelated FK errors)

Command: npm run build
Result: Frontend production build succeeds (Next.js 14.0.4, type-check passed)

End-to-end pipeline test (fresh SQLite DB /tmp/e2e_test4.sqlite):
- Seeded with 20 agents, 7 departments
- All 10 CLIPPING_STAGES passed on task id=3
- Verified persistent render outputs on disk at /tmp/flowhub-renders/
  (story/fast/cinematic variants v1-v3)
- Next.js dev server on port 3111; /flow-command-centre returns HTTP 200
```

## Submitting a Video

1. Frontend form → `POST /api/flo/clipping/submit`
2. FLO task created → job queued to APScheduler
3. Worker pool discovers pending tasks, claims them
4. Orchestrator routes through 10 pipeline stages
5. Results returned to FLO task and job
6. Render outputs persisted; Command Centre UI updates

## Reviewing Results

- Command Centre displays generated clips, captions, QA scores
- Approve/cancel individual renders via `POST /jobs/{task_id}/approve/{render_id}` / `POST /jobs/{task_id}/cancel/{render_id}`
- Publication blocked until explicit owner approval (`CLIPPING_PUBLISH_ENABLED=false`)
- Play actual rendered video from `/jobs/{task_id}/renders`

## Publication Gate

External publication blocked until explicit owner approval. Configuration: `CLIPPING_PUBLISH_ENABLED=false`. Gate mechanism: `POST /jobs/{id}/approve/{render_id}` requires `approved_by` integer matching the FLO Chief's agent ID. Without approval, renders remain in draft state.