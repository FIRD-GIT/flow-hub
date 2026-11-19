"""
FLO Clipping Worker Tasks
Background workers that process queued clipping jobs.
"""
import logging
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.task import Task
from app.services.clipping_orchestrator import get_orchestrator
from app.utils.clock import naive_utcnow

logger = logging.getLogger("flow.clipping_tasks")


def process_pending_clipping_jobs():
    """
    Main worker entrypoint: find pending clipping jobs and process their next stage.
    Can be called periodically by APScheduler.
    """
    db = SessionLocal()
    try:
        orchestrator = get_orchestrator(db)

        # Find parent clipping tasks that are pending/in_progress and have a next stage
        pending_tasks = db.query(Task).filter(
            Task.department == "clipping",
            Task.parent_id.is_(None),
            Task.status.in_(["pending", "in_progress"]),
        ).all()

        processed = 0
        for task in pending_tasks:
            try:
                result = orchestrator.process_next_stage(task.id)
                if result.get("success"):
                    processed += 1
                    logger.info(f"Processed stage {result.get('stage')} for clipping job {task.id}")
                else:
                    logger.warning(f"Stage processing failed for job {task.id}: {result.get('error')}")
            except Exception as e:
                logger.exception(f"Error processing clipping job {task.id}")

        logger.info(f"Clipping worker processed {processed} jobs")
        return {"processed": processed}

    finally:
        db.close()


def retry_failed_clipping_jobs():
    """Retry failed clipping jobs that are ready for retry."""
    db = SessionLocal()
    try:
        orchestrator = get_orchestrator(db)

        # Find parent tasks that failed but have retry available
        failed_tasks = db.query(Task).filter(
            Task.department == "clipping",
            Task.parent_id.is_(None),
            Task.status == "failed",
            Task.retry_count < Task.max_retries,
        ).all()

        retried = 0
        for task in failed_tasks:
            # Check if next_retry_at has passed
            if task.next_retry_at and task.next_retry_at <= naive_utcnow():
                result = orchestrator.retry_job(task.id)
                if result.get("success"):
                    retried += 1
                    logger.info(f"Retrying clipping job {task.id} from stage {result.get('resumed_stage')}")

        logger.info(f"Clipping retry worker retried {retried} jobs")
        return {"retried": retried}

    finally:
        db.close()


def check_stalled_clipping_jobs():
    """Check for clipping jobs that appear stuck and attempt recovery."""
    db = SessionLocal()
    try:
        # Find tasks that have been in_progress for a long time
        stall_threshold = naive_utcnow() - timedelta(minutes=30)

        stalled = db.query(Task).filter(
            Task.department == "clipping",
            Task.parent_id.is_(None),
            Task.status == "in_progress",
            Task.updated_at < stall_threshold,
        ).all()

        recovered = 0
        for task in stalled:
            logger.warning(f"Clipping job {task.id} appears stalled at stage {task.clipping_stage}, attempting recovery")
            # Reset to pending so it can be reprocessed
            task.status = "pending"
            task.retry_count += 1
            db.commit()
            recovered += 1

        logger.info(f"Clipping stall recovery: {recovered} jobs reset")
        return {"recovered": recovered}

    finally:
        db.close()