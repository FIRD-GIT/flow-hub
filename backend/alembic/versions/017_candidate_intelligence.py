"""Add deterministic candidate relations and comparative review records."""

from alembic import op
import sqlalchemy as sa

revision = "017"
down_revision = "016"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "candidate_relations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_a_id", sa.Integer(), nullable=False),
        sa.Column("candidate_b_id", sa.Integer(), nullable=False),
        sa.Column("relation_type", sa.String(30), nullable=False),
        sa.Column("similarity", sa.Float(), nullable=False),
        sa.Column("reasons", sa.Text(), nullable=False),
        sa.Column("analysis_version", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_a_id"], ["clip_candidates.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["candidate_b_id"], ["clip_candidates.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("candidate_a_id", "candidate_b_id", "analysis_version", name="uq_candidate_relation_pair"),
    )
    op.create_index("ix_candidate_relations_id", "candidate_relations", ["id"], unique=False)
    op.create_index("ix_candidate_relations_candidate_a_id", "candidate_relations", ["candidate_a_id"], unique=False)
    op.create_index("ix_candidate_relations_candidate_b_id", "candidate_relations", ["candidate_b_id"], unique=False)
    op.create_table(
        "candidate_comparisons",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("comparison_id", sa.String(100), nullable=False),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("preference", sa.String(30), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["clip_candidates.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("comparison_id", "candidate_id", name="uq_candidate_comparison_vote"),
    )
    op.create_index("ix_candidate_comparisons_id", "candidate_comparisons", ["id"], unique=False)
    op.create_index("ix_candidate_comparisons_comparison_id", "candidate_comparisons", ["comparison_id"], unique=False)
