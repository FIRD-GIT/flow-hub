# Architecture Snapshot

## System Overview

The FLOW HUB clipping integration consists of three main layers:
1. **FLO Orchestration Layer** (primary worktree)
2. **Clipping Implementation Layer** (didactic-happiness worktree)
3. **Integration Layer** (correlation between FLO tasks and clipping jobs)

## Component Diagram

```
+----------------+       +-------------------+       +-------------------+
| FLO Frontend   |<----->| FLO Backend API   |<----->| Clipping Backend  |
| (React)        |       | (FastAPI)         |       | (FastAPI)         |
+----------------+       +-------------------+       +-------------------+
        |                         |                         |
        v                         v                         v
+----------------+       +-------------------+       +-------------------+
| Clipping       |       | Clipping          |       | Clipping          |
| Orchestrator   |       | Tasks             |       | Orchestrator      |
| (Service)      |       | (Tasks)           |       | (Tasks)           |
+----------------+       +-------------------+       +-------------------+
        |                         |                         |
        v                         v                         v
+----------------+       +-------------------+       +-------------------+
| APScheduler    |<----->| Database (SQLite) |<----->| Database (PostgreSQL)|
| (Jobs)         |       | (Primary)         |       | (Production)        |
+----------------+       +-------------------+       +-------------------+
```

## Key Components

### 1. FLO Orchestration Layer
- **Main branch**: `fird-git-flo-orchestration` (HEAD `c23a716`)
- **Core services**: 
  - `clipping_orchestrator.py` - Core FLO→clipping mapping
  - `flo_delegation.py` - Primary FLO→clipping delegation
  - `clipping_tasks.py` - Stage processing logic
- **API endpoints**: `/api/flo/clipping/*` (submit, status, candidates, renders, approve, cancel)

### 2. Clipping Implementation Layer
- **Worktree**: `/Users/firdab/.copilot/copilot-worktrees/flow-hub/fird-git-didactic-happiness`
- **Branch**: `fird-git-documentation-foundation` (HEAD `5e057cf`)
- **Core services**:
  - `clipping_orchestrator.py` - Original implementation
  - `clipping_tasks.py` - Stage processing
  - `clipping_delegation.py` - Primary delegation (now removed from primary)
- **Migrations**: 008–020 (022 added to primary)

### 3. Integration Layer
- **Correlation**: FLO task ↔ clipping job via `clipping_job_id`, `clipping_render_id`, `clipping_stage`
- **Data model changes**:
  - `task`: `clipping_job_id`, `clipping_render_id`, `clipping_stage`, `clipping_asset_id`, `clipping_candidate_id`
  - `analysis_job`: `clipping_stage`
  - `render_output`: `approved_by` (Integer)
- **Worker jobs**: APScheduler (2min, 5min, 10min intervals)

## Data Flow

1. **User submits video** via frontend → `POST /api/flo/clipping/submit`
2. **FLO task created** with `clipping_asset_id` and `clipping_stage=media_ingestion`
3. **APScheduler** detects pending clipping job → claims it
4. **Clipping orchestrator** routes to appropriate stage worker
5. **Stage processing** runs through 10 pipeline stages
6. **Render outputs** persisted to `/tmp/flowhub-renders/`
7. **Results returned** to FLO task and job
8. **Command Centre UI** updates with progress and results

## Database Schema Changes

| Table | Column | Type | Description |
|-------|--------|------|-------------|
| `task` | `clipping_job_id` | Integer, nullable | ID of clipping job |
| `task` | `clipping_render_id` | Integer, nullable | ID of render output |
| `task` | `clipping_stage` | String(50), nullable | Current stage in pipeline |
| `task` | `clipping_asset_id` | Integer, nullable | Asset ID from FLO task |
| `task` | `clipping_candidate_id` | Integer, nullable | Selected candidate ID |
| `analysis_job` | `clipping_stage` | String(50), nullable | Current stage |
| `render_output` | `approved_by` | Integer, nullable | Approver agent ID (was String(255)) |
| `department` | `head_agent_id` | Integer, nullable | Department head agent ID |

## Migration Chain

Primary worktree: `fird-git-fuzzy-barnacle` (HEAD `c23a716`)
- Migrations 001–021: Pre-existing FLO orchestration
- Migration 022: `022_flo_clipping_integration.py` - added clipping correlation columns, fixed `approved_by` type

Reference worktree: `fird-git-didactic-happiness` (HEAD `5e057cf`)
- Migrations 008–020: Original clipping implementation
- Migration 021: `021_flo_orchestration.py` - FLO orchestration layer

## Integration Strategy

**Safe Integration Method**: **Incremental migration + dual-write pattern**
- Keep both worktrees active during integration
- Use migration 022 to align schema
- Use `clipping_orchestrator.py` to map FLO tasks to clipping jobs
- Maintain backward compatibility until all FLO tasks use clipping

## Security Considerations

- **Publication gate**: `CLIPPING_PUBLISH_ENABLED=false` — external publish requires explicit approval
- **Access control**: Clipping jobs require department head agent in DB
- **Data isolation**: Clipping renders stored in `/tmp/flowhub-renders/` (separate from FLO data)
- **Audit trail**: All clipping job states tracked in FLO task and render output tables

## Dependencies

- **Frontend**: Next.js 14.0.4, TypeScript interfaces in `clipping.ts`
- **Backend**: FastAPI, SQLAlchemy, Alembic, PyAV 19.0.2, Whisper (base model)
- **Infrastructure**: SQLite for testing, PostgreSQL for production
- **Tools**: APScheduler, FastAPI, Docker (recommended for production)