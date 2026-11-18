"""Add traceable uncertain gameplay event taxonomy records."""

from alembic import op
import sqlalchemy as sa

revision = "015"
down_revision = "014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "gameplay_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("analysis_job_id", sa.Integer(), nullable=True),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(100), nullable=False, server_default="unknown"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("evidence_type", sa.String(100), nullable=False),
        sa.Column("detection_method", sa.String(100), nullable=False),
        sa.Column("analysis_version", sa.String(100), nullable=False),
        sa.Column("uncertainty", sa.Text(), nullable=True),
        sa.Column("context_before_ms", sa.Integer(), nullable=True),
        sa.Column("context_after_ms", sa.Integer(), nullable=True),
        sa.Column("reviewer_decision", sa.String(30), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_gameplay_events_id", "gameplay_events", ["id"], unique=False)
    op.create_index("ix_gameplay_events_asset_id", "gameplay_events", ["asset_id"], unique=False)
    op.create_index("ix_gameplay_events_analysis_job_id", "gameplay_events", ["analysis_job_id"], unique=False)


def downgrade():
    op.drop_table("gameplay_events")
