"""
FLO Tasks Router
Task queue and delegation endpoints for the FLO orchestration layer.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List

from app.database import get_db
from app.models.task import Task
from app.models.task_activity import TaskActivity
from app.models.department import Department
from app.services import flo_delegation

router = APIRouter()


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: Optional[str] = None
    department: Optional[str] = None
    priority: int = 0
    payload: Optional[Dict[str, Any]] = None
    auto_route: bool = True


class TaskComplete(BaseModel):
    result: Optional[Dict[str, Any]] = None
    success: bool = True


class TaskResponse(BaseModel):
    id: int
    title: str
    description: Optional[str]
    status: str
    priority: int
    department: Optional[str]
    assigned_agent_id: Optional[int]
    created_by_id: Optional[int]
    parent_id: Optional[int]
    payload: Optional[str]
    result: Optional[str]
    error_message: Optional[str]
    created_at: Any

    class Config:
        from_attributes = True


@router.post("/tasks", response_model=TaskResponse)
def create_task(req: TaskCreate, db: Session = Depends(get_db)):
    """Create a task; optionally auto-route it to its department head."""
    if req.auto_route and req.department:
        result = flo_delegation.delegate(
            db,
            title=req.title,
            description=req.description,
            department=req.department,
            priority=req.priority,
            payload=req.payload,
        )
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Delegation failed"))
        task = db.query(Task).filter(Task.id == result["task_id"]).first()
    else:
        task = flo_delegation.create_task(
            db,
            title=req.title,
            description=req.description,
            department=req.department,
            priority=req.priority,
            payload=req.payload,
        )
    return task


@router.get("/tasks")
def list_tasks(
    status: Optional[str] = None,
    department: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    """List tasks with optional filters."""
    tasks = flo_delegation.get_task_queue(db, status=status, department=department)[:limit]
    return [
        {
            "id": t.id,
            "title": t.title,
            "description": t.description,
            "status": t.status,
            "priority": t.priority,
            "department": t.department,
            "assigned_agent_id": t.assigned_agent_id,
            "created_by_id": t.created_by_id,
            "parent_id": t.parent_id,
            "payload": t.payload,
            "result": t.result,
            "error_message": t.error_message,
            "created_at": t.created_at.isoformat() if t.created_at else None,
            "updated_at": t.updated_at.isoformat() if t.updated_at else None,
        }
        for t in tasks
    ]


@router.get("/tasks/{task_id}")
def get_task(task_id: int, db: Session = Depends(get_db)):
    """Get a single task with its activity trail."""
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    activities = (
        db.query(TaskActivity)
        .filter(TaskActivity.task_id == task_id)
        .order_by(TaskActivity.timestamp.asc())
        .all()
    )

    return {
        "id": task.id,
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "priority": task.priority,
        "department": task.department,
        "assigned_agent_id": task.assigned_agent_id,
        "created_by_id": task.created_by_id,
        "parent_id": task.parent_id,
        "payload": task.payload,
        "result": task.result,
        "error_message": task.error_message,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "updated_at": task.updated_at.isoformat() if task.updated_at else None,
        "activities": [
            {
                "id": a.id,
                "action": a.action,
                "details": a.details,
                "agent_id": a.agent_id,
                "timestamp": a.timestamp.isoformat() if a.timestamp else None,
            }
            for a in activities
        ],
    }


@router.post("/tasks/{task_id}/route")
def route_task(task_id: int, db: Session = Depends(get_db)):
    """Route a task to its department head."""
    result = flo_delegation.route_task(db, task_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Routing failed"))
    return result


@router.post("/tasks/{task_id}/escalate")
def escalate_task(task_id: int, specialist_id: Optional[int] = None, db: Session = Depends(get_db)):
    """Escalate a task from department head to a specialist."""
    result = flo_delegation.escalate_to_specialist(db, task_id, specialist_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Escalation failed"))
    return result


@router.post("/tasks/{task_id}/complete")
def complete_task(task_id: int, req: TaskComplete, db: Session = Depends(get_db)):
    """Mark a task complete or failed."""
    result = flo_delegation.complete_task(db, task_id, req.result, req.success)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Completion failed"))
    return result


@router.post("/tasks/{task_id}/cancel")
def cancel_task(task_id: int, reason: Optional[str] = None, db: Session = Depends(get_db)):
    """Cancel a task."""
    result = flo_delegation.cancel_task(db, task_id, reason)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error", "Cancellation failed"))
    return result


@router.get("/departments")
def list_departments(db: Session = Depends(get_db)):
    """List all departments and their heads."""
    depts = db.query(Department).all()
    return [
        {
            "id": d.id,
            "name": d.name,
            "description": d.description,
            "head_agent_id": d.head_agent_id,
            "status": d.status,
        }
        for d in depts
    ]


@router.post("/departments/initialize")
def initialize_departments(db: Session = Depends(get_db)):
    """Ensure all default departments exist."""
    depts = flo_delegation.initialize_departments(db)
    return [
        {"id": d.id, "name": d.name, "head_agent_id": d.head_agent_id}
        for d in depts
    ]
