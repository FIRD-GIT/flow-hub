"""Add versioned evidence segments for clip candidates."""

from alembic import op
import sqlalchemy as sa

revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "clip_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(100), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("analysis_version", sa.String(100), nullable=False, server_default="manual"),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["clip_candidates.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_clip_evidence_id", "clip_evidence", ["id"], unique=False)
    op.create_index("ix_clip_evidence_candidate_id", "clip_evidence", ["candidate_id"], unique=False)


def downgrade():
    op.drop_table("clip_evidence")
