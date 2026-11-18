"""Add resumable, idempotent clipping analysis jobs."""

from alembic import op
import sqlalchemy as sa

revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "analysis_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(100), nullable=False, server_default="fixture_candidate_generation"),
        sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("checkpoint", sa.String(255), nullable=False, server_default="created"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("idempotency_key", name="uq_analysis_job_idempotency_key"),
    )
    op.create_index("ix_analysis_jobs_id", "analysis_jobs", ["id"], unique=False)
    op.create_index("ix_analysis_jobs_asset_id", "analysis_jobs", ["asset_id"], unique=False)


def downgrade():
    op.drop_table("analysis_jobs")
