"""Persist deterministic visual frame-difference signals."""

from alembic import op
import sqlalchemy as sa

revision = "014"
down_revision = "013"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "visual_signals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("asset_id", sa.Integer(), nullable=False),
        sa.Column("timestamp_ms", sa.Integer(), nullable=False),
        sa.Column("frame_index", sa.Integer(), nullable=False),
        sa.Column("activity_score", sa.Float(), nullable=False),
        sa.Column("scene_change_score", sa.Float(), nullable=False),
        sa.Column("method", sa.String(100), nullable=False),
        sa.Column("analysis_version", sa.String(100), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["asset_id"], ["media_assets.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_visual_signals_id", "visual_signals", ["id"], unique=False)
    op.create_index("ix_visual_signals_asset_id", "visual_signals", ["asset_id"], unique=False)


def downgrade():
    op.drop_table("visual_signals")
