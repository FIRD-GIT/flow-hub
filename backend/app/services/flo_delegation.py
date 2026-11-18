"""
FLO Delegation Service
Chief of Staff delegation protocol: FLO -> Department Head -> Specialist

Handles task creation, routing, assignment and status tracking for the
FLOW HUB organisational hierarchy.
"""
import json
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session

from app.models.agent import Agent
from app.models.task import Task
from app.models.task_activity import TaskActivity
from app.models.department import Department
from app.models.activity_log import ActivityLog
from app.utils.clock import naive_utcnow


def get_flo(db: Session) -> Optional[Agent]:
    """The Chief of Staff agent."""
    return db.query(Agent).filter(Agent.type == "chief").first()


def get_department_head(db: Session, department: str) -> Optional[Agent]:
    """The head agent for a department."""
    return (
        db.query(Agent)
        .filter(Agent.department == department, Agent.type == "department")
        .first()
    )


def get_specialists(db: Session, department: str) -> List[Agent]:
    """All specialist agents in a department."""
    return (
        db.query(Agent)
        .filter(Agent.department == department, Agent.type == "specialist")
        .all()
    )


def create_task(
    db: Session,
    title: str,
    description: Optional[str] = None,
    department: Optional[str] = None,
    priority: int = 0,
    payload: Optional[Dict[str, Any]] = None,
    created_by_id: Optional[int] = None,
    parent_id: Optional[int] = None,
) -> Task:
    """Create a task, optionally assigned to a department."""
    task = Task(
        title=title,
        description=description,
        department=department,
        priority=priority,
        payload=json.dumps(payload) if payload else None,
        created_by_id=created_by_id,
        parent_id=parent_id,
        status="pending",
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    _log_task_activity(db, task.id, created_by_id, "created", f"Task created: {title}")
    return task


def route_task(db: Session, task_id: int) -> Dict[str, Any]:
    """
    Route a task to the correct department head.
    Returns assignment result with the assigned agent.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return {"success": False, "error": "Task not found"}

    if not task.department:
        return {"success": False, "error": "Task has no department; cannot route"}

    head = get_department_head(db, task.department)
    if not head:
        return {"success": False, "error": f"No department head for '{task.department}'"}

    task.assigned_agent_id = head.id
    task.status = "assigned"
    db.commit()
    db.refresh(task)

    _log_task_activity(db, task.id, head.id, "assigned", f"Routed to {head.name}")
    return {
        "success": True,
        "task_id": task.id,
        "assigned_agent_id": head.id,
        "assigned_agent_name": head.name,
        "department": task.department,
    }


def escalate_to_specialist(
    db: Session, task_id: int, specialist_id: Optional[int] = None
) -> Dict[str, Any]:
    """
    Department head escalates a task to a specialist.
    If no specialist specified, picks the first available in the department.
    """
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return {"success": False, "error": "Task not found"}

    if not task.department:
        return {"success": False, "error": "Task has no department"}

    specialists = get_specialists(db, task.department)
    if not specialists:
        return {"success": False, "error": f"No specialists in '{task.department}'"}

    if specialist_id:
        specialist = next((s for s in specialists if s.id == specialist_id), None)
        if not specialist:
            return {"success": False, "error": f"Specialist {specialist_id} not in '{task.department}'"}
    else:
        specialist = specialists[0]

    task.assigned_agent_id = specialist.id
    task.status = "in_progress"
    db.commit()
    db.refresh(task)

    _log_task_activity(db, task.id, specialist.id, "escalated", f"Escalated to {specialist.name}")
    return {
        "success": True,
        "task_id": task.id,
        "specialist_id": specialist.id,
        "specialist_name": specialist.name,
    }


def complete_task(
    db: Session, task_id: int, result: Optional[Dict[str, Any]] = None, success: bool = True
) -> Dict[str, Any]:
    """Mark a task complete or failed, recording its result."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return {"success": False, "error": "Task not found"}

    task.status = "completed" if success else "failed"
    if result:
        task.result = json.dumps(result)
    if not success and isinstance(result, dict):
        task.error_message = result.get("error")

    db.commit()
    db.refresh(task)

    _log_task_activity(
        db, task.id, task.assigned_agent_id,
        "completed" if success else "failed",
        f"Task {'completed' if success else 'failed'}",
    )

    # Update agent stats
    if task.assigned_agent_id:
        agent = db.query(Agent).filter(Agent.id == task.assigned_agent_id).first()
        if agent:
            agent.tasks_completed = (agent.tasks_completed or 0) + 1
            agent.last_active = naive_utcnow()
            db.commit()

    return {
        "success": True,
        "task_id": task.id,
        "status": task.status,
        "result": result,
    }


def cancel_task(db: Session, task_id: int, reason: Optional[str] = None) -> Dict[str, Any]:
    """Cancel a task."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        return {"success": False, "error": "Task not found"}

    task.status = "cancelled"
    task.error_message = reason
    db.commit()
    db.refresh(task)

    _log_task_activity(db, task.id, None, "cancelled", reason or "Cancelled")
    return {"success": True, "task_id": task.id, "status": "cancelled"}


def get_task_queue(db: Session, status: Optional[str] = None, department: Optional[str] = None) -> List[Task]:
    """Query task queue with optional filters."""
    q = db.query(Task)
    if status:
        q = q.filter(Task.status == status)
    if department:
        q = q.filter(Task.department == department)
    return q.order_by(Task.priority.desc(), Task.created_at.asc()).all()


def delegate(
    db: Session,
    title: str,
    description: Optional[str] = None,
    department: Optional[str] = None,
    priority: int = 0,
    payload: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Full delegation flow: FLO creates a task and routes it to the department head.
    This is the primary entrypoint for FLO's chief-of-staff behaviour.
    """
    flo = get_flo(db)
    created_by_id = flo.id if flo else None

    task = create_task(
        db,
        title=title,
        description=description,
        department=department,
        priority=priority,
        payload=payload,
        created_by_id=created_by_id,
    )

    result = route_task(db, task.id)
    if result["success"]:
        _log_activity(
            db, created_by_id, "delegation",
            f"FLO delegated '{title}' to {result['assigned_agent_name']}"
        )

    return result


def _log_task_activity(
    db: Session, task_id: int, agent_id: Optional[int], action: str, details: str
) -> None:
    entry = TaskActivity(
        task_id=task_id, agent_id=agent_id, action=action, details=details
    )
    db.add(entry)
    db.commit()


def _log_activity(
    db: Session, agent_id: Optional[int], action: str, details: str
) -> None:
    log = ActivityLog(
        agent_id=agent_id, action=action, details=details, success=True
    )
    db.add(log)
    db.commit()


def initialize_departments(db: Session) -> List[Department]:
    """
    Create the department records and wire them to their head agents.
    Idempotent: skips departments that already exist.
    """
    default_departments = [
        ("clipping", "Video clipping, editing and rendering operations"),
        ("jobs", "Job discovery, applications and follow-ups"),
        ("trading", "Signal generation, backtesting and paper trading"),
        ("health", "Service monitoring and infrastructure health"),
        ("marketing", "Marketing and audience growth"),
        ("client_work", "Client delivery and account work"),
        ("innovation", "Research and experimental projects"),
    ]

    created = []
    for name, desc in default_departments:
        existing = db.query(Department).filter(Department.name == name).first()
        if existing:
            created.append(existing)
            continue

        head = get_department_head(db, name)
        dept = Department(
            name=name,
            description=desc,
            head_agent_id=head.id if head else None,
            status="active",
        )
        db.add(dept)
        db.commit()
        db.refresh(dept)
        created.append(dept)

    return created
