"""Add supervised local render outputs and candidate render jobs."""

from alembic import op
import sqlalchemy as sa

revision = "018"
down_revision = "017"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("analysis_jobs") as batch_op:
        batch_op.add_column(sa.Column("candidate_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            "fk_analysis_jobs_candidate_id",
            "clip_candidates",
            ["candidate_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "render_outputs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("candidate_id", sa.Integer(), nullable=False),
        sa.Column("source_path", sa.String(2000), nullable=False),
        sa.Column("output_path", sa.String(2000), nullable=False),
        sa.Column("style", sa.String(50), nullable=False, server_default="vertical"),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("audio_present", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("source_sha256", sa.String(64), nullable=True),
        sa.Column("settings_json", sa.Text(), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="completed"),
        sa.Column("render_seconds", sa.Float(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["candidate_id"], ["clip_candidates.id"], ondelete="CASCADE"),
        sa.UniqueConstraint("output_path", name="uq_render_output_path"),
    )
    op.create_index("ix_render_outputs_id", "render_outputs", ["id"], unique=False)
    op.create_index("ix_render_outputs_candidate_id", "render_outputs", ["candidate_id"], unique=False)


def downgrade():
    op.drop_table("render_outputs")
    with op.batch_alter_table("analysis_jobs") as batch_op:
        batch_op.drop_constraint("fk_analysis_jobs_candidate_id", type_="foreignkey")
        batch_op.drop_column("candidate_id")
