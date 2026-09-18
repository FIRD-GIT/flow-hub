"""Add local application activity history.

Revision ID: 003
Revises: 002
"""
from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "job_activities" not in inspector.get_table_names():
        op.create_table(
            "job_activities",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("action", sa.String(100), nullable=False),
            sa.Column("details", sa.Text(), nullable=False),
            sa.Column("timestamp", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column("success", sa.Boolean(), server_default=sa.true(), nullable=False),
        )
    index_names = {index["name"] for index in inspector.get_indexes("job_activities")}
    if "ix_job_activities_job_id" not in index_names:
        op.create_index("ix_job_activities_job_id", "job_activities", ["job_id"])


def downgrade():
    op.drop_index("ix_job_activities_job_id", table_name="job_activities")
    op.drop_table("job_activities")