from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List

from app.database import get_db
from app.models.health_check import HealthCheck
from app.schemas.health_check import HealthCheckCreate, HealthCheckResponse

router = APIRouter()


@router.get("/", response_model=List[HealthCheckResponse])
async def get_all_health(db: Session = Depends(get_db)):
    return db.query(HealthCheck).order_by(HealthCheck.last_check.desc()).all()


@router.post("/", response_model=HealthCheckResponse)
async def create_health(health: HealthCheckCreate, db: Session = Depends(get_db)):
    db_health = HealthCheck(**health.model_dump())
    db.add(db_health)
    db.commit()
    db.refresh(db_health)
    return db_health


@router.get("/{service_name}")
async def get_service_health(service_name: str, db: Session = Depends(get_db)):
    health = (
        db.query(HealthCheck)
        .filter(HealthCheck.service_name == service_name)
        .order_by(HealthCheck.last_check.desc())
        .first()
    )
    if not health:
        return {"service_name": service_name, "status": "unknown"}
    return health