"""Add application tracker fields and status compatibility.

Revision ID: 002
Revises: 001
"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("jobs", "date_applied", existing_type=sa.DateTime(), nullable=True)
    op.add_column("jobs", sa.Column("job_url", sa.String(500), nullable=True))
    op.add_column("jobs", sa.Column("deadline", sa.DateTime(), nullable=True))
    op.add_column("jobs", sa.Column("next_action_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE jobs SET status = 'saved' WHERE status = 'active'")
    op.execute("UPDATE jobs SET status = 'applied' WHERE status = 'pending'")


def downgrade():
    op.drop_column("jobs", "next_action_at")
    op.drop_column("jobs", "deadline")
    op.drop_column("jobs", "job_url")
    op.alter_column("jobs", "date_applied", existing_type=sa.DateTime(), nullable=False)