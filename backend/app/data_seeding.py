from app.database import get_db
from app.models.agent import Agent
from app.models.task import Task
from app.models.task_activity import TaskActivity
from app.models.department import Department
from app.models.render_output import RenderOutput
from app.models.clip_candidate import ClipCandidate

from app.config import settings
from app.database import SessionLocal
from app.services import agent_manager
from app.services import flo_delegation


def initialize_data():
    """Seed default agents, departments, and clipping-related data."""
    db = SessionLocal()
    try:
        agent_manager.initialize_agents(db)
        flo_delegation.initialize_departments(db)
    finally:
        db.close()
