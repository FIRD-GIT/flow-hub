"""
Health Check Tasks - runs every 1 minute

Results are persisted (one HealthCheck row per service, updated in place) so
the Health page and GET /api/health reflect the latest scheduled checks.
"""
import logging

from sqlalchemy.exc import SQLAlchemyError

from app.database import SessionLocal
from app.models.health_check import HealthCheck
from app.services.health_monitor import check_all_services

logger = logging.getLogger("flow.health.tasks")


async def run_health_checks():
    results = await check_all_services()
    db = SessionLocal()
    try:
        for result in results:
            row = (
                db.query(HealthCheck)
                .filter(HealthCheck.service_name == result["service_name"])
                .first()
            )
            if row is None:
                row = HealthCheck(
                    service_name=result["service_name"],
                    service_type=result.get("service_type", "internal"),
                )
                db.add(row)
            row.service_type = result.get("service_type", row.service_type)
            row.status = result["status"]
            row.last_check = result["last_check"]
            row.response_time_ms = result["response_time_ms"]
            row.error_message = result["error_message"]
            row.uptime_percent = result["uptime_percent"]
        db.commit()
        logger.info(
            "Scheduled health check complete: %d services checked",
            len(results),
        )
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to persist scheduled health check results")
    finally:
        db.close()