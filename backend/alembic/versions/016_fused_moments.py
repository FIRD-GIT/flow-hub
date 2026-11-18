"""Persist multimodal fused moments and candidate traceability."""

from alembic import op
import sqlalchemy as sa

revision = "016"
down_revision = "015"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "fused_moments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("analysis_job_id", sa.Integer(), nullable=True),
        sa.Column("start_ms", sa.Integer(), nullable=False),
        sa.Column("end_ms", sa.Integer(), nullable=False),
        sa.Column("evidence_json", sa.Text(), nullable=False),
        sa.Column("context_explanation", sa.Text(), nullable=False),
        sa.Column("boundary_rationale", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("uncertainty", sa.Text(), nullable=True),
        sa.Column("analysis_version", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["analysis_job_id"], ["analysis_jobs.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_fused_moments_id", "fused_moments", ["id"], unique=False)
    op.create_index("ix_fused_moments_asset_id", "fused_moments", ["asset_id"], unique=False)
    op.create_index("ix_fused_moments_analysis_job_id", "fused_moments", ["analysis_job_id"], unique=False)
    with op.batch_alter_table("clip_candidates") as batch_op:
        batch_op.add_column(sa.Column("fused_moment_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("evidence_json", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("context_explanation", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("boundary_rationale", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("uncertainty", sa.Text(), nullable=True))
        batch_op.create_foreign_key(
            "fk_clip_candidates_fused_moment_id",
            "fused_moments",
            ["fused_moment_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade():
    with op.batch_alter_table("clip_candidates") as batch_op:
        batch_op.drop_constraint("fk_clip_candidates_fused_moment_id", type_="foreignkey")
        batch_op.drop_column("uncertainty")
        batch_op.drop_column("boundary_rationale")
        batch_op.drop_column("context_explanation")
        batch_op.drop_column("evidence_json")
        batch_op.drop_column("fused_moment_id")
    op.drop_table("fused_moments")
