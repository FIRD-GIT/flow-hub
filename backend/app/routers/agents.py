from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from typing import List, Optional
import logging

from app.database import get_db
from app.models.agent import Agent
from app.models.activity_log import ActivityLog
from app.schemas.agent import AgentCreate, AgentUpdate, AgentResponse

logger = logging.getLogger("flow.agents")

router = APIRouter()


@router.get("/", response_model=List[AgentResponse])
async def list_agents(
    department: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    agent_type: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    query = db.query(Agent)
    if department:
        query = query.filter(Agent.department == department)
    if status:
        query = query.filter(Agent.status == status)
    if agent_type:
        query = query.filter(Agent.type == agent_type)
    return query.order_by(Agent.name).all()


@router.post("/", response_model=AgentResponse)
async def create_agent(agent: AgentCreate, db: Session = Depends(get_db)):
    db_agent = Agent(**agent.model_dump())
    db.add(db_agent)
    db.commit()
    db.refresh(db_agent)
    return db_agent


@router.get("/{agent_id}", response_model=AgentResponse)
async def get_agent(agent_id: int, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


@router.put("/{agent_id}", response_model=AgentResponse)
async def update_agent(agent_id: int, agent_update: AgentUpdate, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    for key, value in agent_update.model_dump(exclude_unset=True).items():
        setattr(agent, key, value)
    db.commit()
    db.refresh(agent)
    return agent


@router.get("/{agent_id}/logs")
async def get_agent_logs(agent_id: int, db: Session = Depends(get_db)):
    logs = (
        db.query(ActivityLog)
        .filter(ActivityLog.agent_id == agent_id)
        .order_by(ActivityLog.timestamp.desc())
        .limit(100)
        .all()
    )
    return logs


@router.delete("/{agent_id}")
async def delete_agent(agent_id: int, db: Session = Depends(get_db)):
    agent = db.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    # Preserve the audit trail: activity logs outlive the agent they refer to.
    # agent_id is nullable, so detaching (instead of deleting) keeps history
    # intact and avoids a foreign-key violation on PostgreSQL.
    detached = (
        db.query(ActivityLog)
        .filter(ActivityLog.agent_id == agent_id)
        .update({ActivityLog.agent_id: None}, synchronize_session=False)
    )
    db.delete(agent)
    db.commit()
    logger.info("agent_deleted agent_id=%s activity_logs_detached=%d", agent_id, detached)
    return {"message": "Agent deleted"}