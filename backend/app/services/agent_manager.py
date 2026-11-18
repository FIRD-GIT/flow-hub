"""
Agent Manager Service
Manages agent lifecycle, heartbeats, task assignment
"""
from typing import Dict, Any, List, Optional

from app.models.agent import Agent
from app.models.activity_log import ActivityLog
from app.utils.clock import naive_utcnow


def create_agent(db_session, name: str, agent_type: str, department: Optional[str] = None) -> Agent:
    agent = Agent(
        name=name, type=agent_type, department=department,
        status="active", last_active=naive_utcnow(),
    )
    db_session.add(agent)
    db_session.commit()
    db_session.refresh(agent)
    return agent


def update_heartbeat(db_session, agent_id: int) -> Optional[Agent]:
    agent = db_session.query(Agent).filter(Agent.id == agent_id).first()
    if agent:
        agent.last_active = naive_utcnow()
        db_session.commit()
        db_session.refresh(agent)
    return agent


def assign_task(db_session, agent_id: int, task: str) -> Dict[str, Any]:
    agent = db_session.query(Agent).filter(Agent.id == agent_id).first()
    if not agent:
        return {"success": False, "error": "Agent not found"}

    log = ActivityLog(agent_id=agent_id, action="task_assigned", details=task, success=True)
    db_session.add(log)
    agent.tasks_completed += 1
    agent.last_active = naive_utcnow()
    db_session.commit()
    return {"success": True, "agent_id": agent_id, "task": task}


def initialize_agents(db_session):
    """Initialize default agents including the clipping department."""
    create_agent(db_session, "FLOW", "chief", None)

    # Department heads
    departments = ["jobs", "trading", "health", "marketing", "client_work", "innovation", "clipping"]
    for dept in departments:
        create_agent(db_session, f"{dept.title()} Head", "department", dept)

    # Specialists
    specialists = [
        ("Adzuna Scraper", "specialist", "jobs"),
        ("Reed Scraper", "specialist", "jobs"),
        ("GitHub Jobs Scraper", "specialist", "jobs"),
        ("SMC Analyst", "specialist", "trading"),
        ("Backtest Runner", "specialist", "trading"),
        ("Service Monitor", "specialist", "health"),
        ("Agent Monitor", "specialist", "health"),
        # Clipping specialists
        ("Ingestion Agent", "specialist", "clipping"),
        ("Analysis Agent", "specialist", "clipping"),
        ("Candidate Selector", "specialist", "clipping"),
        ("Rendering Agent", "specialist", "clipping"),
        ("Publication Gatekeeper", "specialist", "clipping"),
    ]
    for name, agent_type, department in specialists:
        create_agent(db_session, name, agent_type, department)