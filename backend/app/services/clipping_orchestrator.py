"""
FLO × Clipping Orchestrator
Maps FLO task lifecycle to clipping pipeline stages.

This is the core integration service that:
1. Creates a FLO task for a clipping job (parent)
2. Creates subtasks for each pipeline stage
3. Executes the actual pipeline via clipping analysis jobs
4. Propagates status back to FLO tasks
5. Handles retries, cancellation and escalation
"""
import json
import logging
import uuid
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.task import Task
from app.models.task_activity import TaskActivity
from app.models.department import Department
from app.models.activity_log import ActivityLog
from app.models.analysis_job import AnalysisJob
from app.models.media_asset import MediaAsset
from app.models.clip_candidate import ClipCandidate
from app.models.render_output import RenderOutput
from app.models.render_quality_check import RenderQualityCheck
from app.schemas.clipping import MediaAssetCreate
from app.services.flo_delegation import (
    get_flo, get_department_head, get_specialists,
    create_task, route_task, escalate_to_specialist,
    complete_task, cancel_task, _log_task_activity, _log_activity
)
from app.services.clipping_analysis import (
    run_local_vod_processing,
    run_visual_analysis,
    run_event_detection,
    run_evidence_fusion,
    run_render_candidate,
)
from app.services.candidate_intelligence import run_candidate_intelligence
from app.utils.clock import naive_utcnow

logger = logging.getLogger("flow.clipping_orchestrator")


# Pipeline stage definitions matching analysis job kinds
CLIPPING_STAGES = [
    ("media_ingestion", "local_vod_processing", "Media ingestion and preprocessing"),
    ("visual_analysis", "visual_analysis", "Visual signal extraction"),
    ("event_detection", "event_detection", "Gameplay event detection"),
    ("evidence_fusion", "evidence_fusion", "Evidence fusion and moment detection"),
    ("candidate_intelligence", "candidate_intelligence", "Candidate ranking and selection"),
    ("render_story", "render_candidate:story", "Story editorial render"),
    ("render_fast", "render_candidate:fast", "Fast editorial render"),
    ("render_cinematic", "render_candidate:cinematic", "Cinematic editorial render"),
    ("quality_check", "quality_check", "Render quality validation"),
    ("publication_prep", "publication_prep", "Publication preparation"),
]


class ClippingOrchestrator:
    """
    Orchestrates the clipping pipeline via FLO task delegation.
    """

    def __init__(self, db: Session):
        self.db = db

    def submit_clipping_job(
        self,
        source_path: str,
        title: Optional[str] = None,
        description: Optional[str] = None,
        priority: int = 0,
        payload: Optional[Dict[str, Any]] = None,
        created_by_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Submit a new clipping job to FLO.
        Creates parent task + media asset, returns task_id.
        """
        flo = get_flo(self.db)
        if not created_by_id and flo:
            created_by_id = flo.id

        # Create media asset record
        asset = MediaAsset(
            source_path=source_path,
            sha256=payload.get("sha256") if payload else None,
            mime_type=payload.get("mime_type") if payload else None,
            size_bytes=payload.get("size_bytes") if payload else None,
            duration_ms=payload.get("duration_ms") if payload else None,
            container=payload.get("container") if payload else None,
            audio_codec=payload.get("audio_codec") if payload else None,
            video_codec=payload.get("video_codec") if payload else None,
            rights_status=payload.get("rights_status", "unknown") if payload else "unknown",
            rights_holder=payload.get("rights_holder") if payload else None,
            permission_reference=payload.get("permission_reference") if payload else None,
            retention_policy=payload.get("retention_policy") if payload else None,
            retention_until=payload.get("retention_until") if payload else None,
            rights_notes=payload.get("rights_notes") if payload else None,
            source_type=payload.get("source_type", "recorded") if payload else "recorded",
            source_url=payload.get("source_url") if payload else None,
            status="uploaded",
        )
        self.db.add(asset)
        self.db.commit()
        self.db.refresh(asset)

        # Create parent FLO task
        parent_payload = {
            "asset_id": asset.id,
            "source_path": source_path,
            "stages": [stage[0] for stage in CLIPPING_STAGES],
        }
        if payload:
            parent_payload.update(payload)

        parent_task = create_task(
            self.db,
            title=title or f"Clipping job: {source_path}",
            description=description or f"Process {source_path} through clipping pipeline",
            department="clipping",
            priority=priority,
            payload=json.dumps(parent_payload),
            created_by_id=created_by_id,
        )

        # Set clipping correlation on parent task
        parent_task.clipping_asset_id = asset.id
        parent_task.clipping_stage = "media_ingestion"
        self.db.commit()

        _log_activity(
            self.db, created_by_id, "clipping_job_submitted",
            f"Clipping job submitted: task {parent_task.id}, asset {asset.id}"
        )

        return {
            "success": True,
            "task_id": parent_task.id,
            "asset_id": asset.id,
            "status": "submitted",
        }

    def get_job_status(self, task_id: int) -> Dict[str, Any]:
        """Get full status of a clipping job including all subtasks."""
        parent = self.db.query(Task).filter(Task.id == task_id).first()
        if not parent:
            return {"success": False, "error": "Task not found"}

        # Get subtasks
        subtasks = self.db.query(Task).filter(Task.parent_id == task_id).all()

        # Get associated analysis jobs
        asset_id = parent.clipping_asset_id
        analysis_jobs = []
        if asset_id:
            analysis_jobs = self.db.query(AnalysisJob).filter(
                AnalysisJob.asset_id == asset_id
            ).order_by(AnalysisJob.created_at.asc()).all()

        # Get render outputs
        render_outputs = []
        if asset_id:
            candidates = self.db.query(ClipCandidate).filter(
                ClipCandidate.asset_id == asset_id
            ).all()
            for cand in candidates:
                renders = self.db.query(RenderOutput).filter(
                    RenderOutput.candidate_id == cand.id
                ).all()
                render_outputs.extend(renders)

        return {
            "success": True,
            "parent_task": {
                "id": parent.id,
                "title": parent.title,
                "status": parent.status,
                "department": parent.department,
                "clipping_stage": parent.clipping_stage,
                "clipping_asset_id": parent.clipping_asset_id,
                "clipping_job_id": parent.clipping_job_id,
                "clipping_render_id": parent.clipping_render_id,
                "clipping_candidate_id": parent.clipping_candidate_id,
                "retry_count": parent.retry_count,
                "max_retries": parent.max_retries,
                "next_retry_at": parent.next_retry_at,
                "created_at": parent.created_at,
                "updated_at": parent.updated_at,
            },
            "subtasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "status": t.status,
                    "department": t.department,
                    "clipping_stage": t.clipping_stage,
                    "assigned_agent_id": t.assigned_agent_id,
                    "payload": json.loads(t.payload) if t.payload else None,
                    "result": json.loads(t.result) if t.result else None,
                    "error_message": t.error_message,
                    "created_at": t.created_at,
                    "updated_at": t.updated_at,
                }
                for t in subtasks
            ],
            "analysis_jobs": [
                {
                    "id": aj.id,
                    "kind": aj.kind,
                    "status": aj.status,
                    "checkpoint": aj.checkpoint,
                    "progress": aj.progress,
                    "started_at": aj.started_at,
                    "completed_at": aj.completed_at,
                    "attempts": aj.attempts,
                    "error_message": aj.error_message,
                    "task_id": aj.task_id,
                }
                for aj in analysis_jobs
            ],
            "render_outputs": [
                {
                    "id": ro.id,
                    "candidate_id": ro.candidate_id,
                    "style": ro.style,
                    "output_path": ro.output_path,
                    "status": ro.status,
                    "qa_status": ro.qa_status,
                    "qa_score": ro.qa_score,
                    "approved": ro.approved,
                    "task_id": ro.task_id,
                }
                for ro in render_outputs
            ],
        }

    def process_next_stage(self, task_id: int) -> Dict[str, Any]:
        """
        Process the next pipeline stage for a clipping job.
        Called by the background worker.
        """
        parent = self.db.query(Task).filter(Task.id == task_id).first()
        if not parent:
            return {"success": False, "error": "Parent task not found"}

        if parent.department != "clipping":
            return {"success": False, "error": "Not a clipping task"}

        asset_id = parent.clipping_asset_id
        if not asset_id:
            return {"success": False, "error": "No asset associated with task"}

        # Determine current stage
        current_stage = parent.clipping_stage or "media_ingestion"
        stage_idx = next((i for i, (s, _, _) in enumerate(CLIPPING_STAGES) if s == current_stage), 0)

        # Check if we have a subtask already for this stage
        existing_subtask = self.db.query(Task).filter(
            Task.parent_id == task_id,
            Task.clipping_stage == current_stage,
        ).first()

        if existing_subtask:
            if existing_subtask.status == "completed":
                # Move to next stage
                return self._advance_stage(parent, stage_idx + 1)
            elif existing_subtask.status in ("in_progress", "assigned"):
                return {"success": True, "status": "in_progress", "stage": current_stage}
            elif existing_subtask.status == "failed":
                # Retry logic
                return self._handle_retry(parent, existing_subtask, stage_idx)

        # Create subtask for this stage
        stage_name, job_kind, description = CLIPPING_STAGES[stage_idx]
        subtask = create_task(
            self.db,
            title=f"{description} (stage: {stage_name})",
            description=description,
            department="clipping",
            priority=parent.priority,
            payload=json.dumps({
                "asset_id": asset_id,
                "stage": stage_name,
                "job_kind": job_kind,
                "parent_task_id": task_id,
            }),
            created_by_id=parent.created_by_id,
            parent_id=task_id,
        )
        subtask.clipping_asset_id = asset_id
        subtask.clipping_stage = stage_name
        subtask.clipping_job_id = parent.clipping_job_id
        self.db.commit()

        # Route to department head
        route_result = route_task(self.db, subtask.id)
        if not route_result["success"]:
            return {"success": False, "error": f"Failed to route subtask: {route_result.get('error')}"}

        # Escalate to specialist to start work
        escalate_result = escalate_to_specialist(self.db, subtask.id)
        if not escalate_result["success"]:
            return {"success": False, "error": f"Failed to escalate: {escalate_result.get('error')}"}

        # Create and run the analysis job
        job_result = self._create_and_run_analysis_job(asset_id, job_kind, subtask.id)
        if not job_result["success"]:
            return {"success": False, "error": f"Analysis job failed: {job_result.get('error')}"}

        parent.clipping_stage = stage_name
        self.db.commit()

        return {
            "success": True,
            "status": "in_progress",
            "stage": stage_name,
            "subtask_id": subtask.id,
            "analysis_job_id": job_result["job_id"],
        }

    def _create_and_run_analysis_job(
        self, asset_id: int, job_kind: str, task_id: int
    ) -> Dict[str, Any]:
        """Create and run an analysis job, linking it to the FLO task."""
        # Create idempotency key
        idempotency_key = f"{job_kind}-{asset_id}-{task_id}"

        # Check for existing job
        existing = self.db.query(AnalysisJob).filter(
            AnalysisJob.idempotency_key == idempotency_key
        ).first()
        if existing:
            existing.task_id = task_id
            self.db.commit()
            return {"success": True, "job_id": existing.id, "existing": True}

        # Create job
        job = AnalysisJob(
            asset_id=asset_id,
            kind=job_kind,
            status="running",
            checkpoint="started",
            idempotency_key=idempotency_key,
            task_id=task_id,
            progress=0,
            started_at=naive_utcnow(),
        )
        self.db.add(job)
        self.db.commit()
        self.db.refresh(job)

        # Run the actual pipeline function based on kind
        try:
            result = self._execute_pipeline_stage(job_kind, asset_id, job)
            job.status = "completed" if result.get("success") else "failed"
            job.checkpoint = result.get("checkpoint", "completed")
            job.progress = 100
            job.completed_at = naive_utcnow()
            if not result.get("success"):
                job.error_message = result.get("error")
            self.db.commit()
            return {"success": result.get("success", True), "job_id": job.id}
        except Exception as e:
            logger.exception(f"Pipeline stage {job_kind} failed for asset {asset_id}")
            job.status = "failed"
            job.error_message = str(e)
            job.completed_at = naive_utcnow()
            self.db.commit()
            return {"success": False, "error": str(e), "job_id": job.id}

    def _execute_pipeline_stage(
        self, job_kind: str, asset_id: int, job: AnalysisJob
    ) -> Dict[str, Any]:
        """Execute the actual pipeline function for a job kind."""
        if job_kind == "local_vod_processing":
            return self._run_stage(job, asset_id, run_local_vod_processing)
        elif job_kind == "visual_analysis":
            return self._run_stage(job, asset_id, run_visual_analysis)
        elif job_kind == "event_detection":
            return self._run_stage(job, asset_id, run_event_detection)
        elif job_kind == "evidence_fusion":
            return self._run_stage(job, asset_id, run_evidence_fusion)
        elif job_kind == "candidate_intelligence":
            run_candidate_intelligence(self.db)
            return {"success": True, "checkpoint": "completed"}
        elif job_kind.startswith("render_candidate:"):
            style = job_kind.split(":")[1]
            candidate = self.db.query(ClipCandidate).filter(
                ClipCandidate.asset_id == asset_id
            ).order_by(ClipCandidate.score.desc().nullslast()).first()
            if not candidate:
                return {"success": False, "error": "No candidates available for rendering"}
            return self._run_stage(job, asset_id, lambda j, db: run_render_candidate(j, db, style))
        elif job_kind == "quality_check":
            return self._run_quality_check(job)
        elif job_kind == "publication_prep":
            return {"success": True, "checkpoint": "prepared"}
        else:
            return {"success": False, "error": f"Unknown job kind: {job_kind}"}

    def _run_stage(self, job: AnalysisJob, asset_id: int, func) -> Dict[str, Any]:
        """Run a pipeline stage function, catching errors."""
        try:
            func(job, self.db)
            return {"success": True, "checkpoint": "completed"}
        except Exception as e:
            logger.exception(f"Stage failed for job {job.id}")
            return {"success": False, "error": str(e)}

    def _run_quality_check(self, job: AnalysisJob) -> Dict[str, Any]:
        """Run quality checks on the latest render output."""
        render = self.db.query(RenderOutput).filter(
            RenderOutput.candidate_id.in_(
                self.db.query(ClipCandidate.id).filter(ClipCandidate.asset_id == job.asset_id)
            )
        ).order_by(RenderOutput.created_at.desc()).first()

        if not render:
            return {"success": False, "error": "No render output to check"}

        checks = []
        if render.duration_ms >= 1000:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="minimum_duration",
                status="passed",
                measured_value=f"{render.duration_ms}ms",
                message="Duration exceeds 1 second minimum",
            ))
        else:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="minimum_duration",
                status="failed",
                measured_value=f"{render.duration_ms}ms",
                message="Duration below 1 second minimum",
            ))

        if render.width == 720 and render.height == 1280:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="vertical_dimensions",
                status="passed",
                measured_value=f"{render.width}x{render.height}",
                message="Correct vertical dimensions (720x1280)",
            ))
        else:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="vertical_dimensions",
                status="failed",
                measured_value=f"{render.width}x{render.height}",
                message="Incorrect dimensions, expected 720x1280",
            ))

        if render.audio_present:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="audio_present",
                status="passed",
                measured_value="true",
                message="Audio track present",
            ))
        else:
            checks.append(RenderQualityCheck(
                render_output_id=render.id,
                check_name="audio_present",
                status="warning",
                measured_value="false",
                message="No audio track - may be intentional for some content",
            ))

        self.db.add_all(checks)
        self.db.commit()

        failed = [c for c in checks if c.status == "failed"]
        return {
            "success": len(failed) == 0,
            "checkpoint": "quality_check_complete",
            "checks": [{"name": c.check_name, "status": c.status} for c in checks],
        }

    def _advance_stage(self, parent: Task, next_idx: int) -> Dict[str, Any]:
        """Advance parent task to the next stage."""
        if next_idx >= len(CLIPPING_STAGES):
            # All stages complete
            parent.status = "completed"
            parent.clipping_stage = "completed"
            self.db.commit()
            complete_task(self.db, parent.id, {"final_stage": "completed"})
            _log_activity(self.db, parent.created_by_id, "clipping_job_completed",
                         f"Clipping job {parent.id} completed all stages")
            return {"success": True, "status": "completed", "stage": "completed"}

        next_stage = CLIPPING_STAGES[next_idx][0]
        parent.clipping_stage = next_stage
        self.db.commit()
        return {"success": True, "status": "ready", "next_stage": next_stage}

    def _handle_retry(
        self, parent: Task, subtask: Task, stage_idx: int
    ) -> Dict[str, Any]:
        """Handle retry for a failed subtask."""
        subtask.retry_count += 1
        if subtask.retry_count >= subtask.max_retries:
            # Max retries exceeded, mark parent as failed
            parent.status = "failed"
            parent.clipping_stage = "failed"
            self.db.commit()
            complete_task(self.db, parent.id, {"error": "Max retries exceeded"}, success=False)
            return {"success": False, "error": "Max retries exceeded", "stage": "failed"}

        # Schedule retry
        subtask.next_retry_at = naive_utcnow() + timedelta(minutes=5 * subtask.retry_count)
        subtask.status = "pending"
        self.db.commit()

        return {
            "success": True,
            "status": "retry_scheduled",
            "stage": CLIPPING_STAGES[stage_idx][0],
            "retry_count": subtask.retry_count,
            "next_retry_at": subtask.next_retry_at,
        }

    def cancel_job(self, task_id: int, reason: Optional[str] = None) -> Dict[str, Any]:
        """Cancel a clipping job and all its subtasks."""
        parent = self.db.query(Task).filter(Task.id == task_id).first()
        if not parent:
            return {"success": False, "error": "Task not found"}

        # Cancel all subtasks
        subtasks = self.db.query(Task).filter(Task.parent_id == task_id).all()
        for st in subtasks:
            if st.status not in ("completed", "cancelled"):
                cancel_task(self.db, st.id, reason or "Parent cancelled")

        # Cancel parent
        result = cancel_task(self.db, task_id, reason)
        _log_activity(self.db, parent.created_by_id, "clipping_job_cancelled",
                     f"Clipping job {task_id} cancelled: {reason}")
        return result

    def retry_job(self, task_id: int) -> Dict[str, Any]:
        """Retry a failed clipping job from the failed stage."""
        parent = self.db.query(Task).filter(Task.id == task_id).first()
        if not parent:
            return {"success": False, "error": "Task not found"}

        if parent.status not in ("failed", "cancelled"):
            return {"success": False, "error": "Can only retry failed or cancelled jobs"}

        # Reset parent status
        parent.status = "pending"
        parent.retry_count = 0
        # Find failed subtask
        failed_subtask = self.db.query(Task).filter(
            Task.parent_id == task_id,
            Task.status == "failed",
        ).order_by(Task.created_at.desc()).first()

        if failed_subtask:
            parent.clipping_stage = failed_subtask.clipping_stage
            # Reset failed subtask
            failed_subtask.status = "pending"
            failed_subtask.retry_count = 0
            failed_subtask.next_retry_at = None
        else:
            parent.clipping_stage = "media_ingestion"

        self.db.commit()
        _log_activity(self.db, parent.created_by_id, "clipping_job_retried",
                     f"Clipping job {task_id} retried from stage {parent.clipping_stage}")
        return {"success": True, "task_id": task_id, "resumed_stage": parent.clipping_stage}


# Convenience function for direct use
def get_orchestrator(db: Session) -> ClippingOrchestrator:
    return ClippingOrchestrator(db)