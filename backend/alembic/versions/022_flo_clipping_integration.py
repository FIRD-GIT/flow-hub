"""FLO × Clipping integration: correlate tasks to clipping jobs and render outputs.

Revision: 022
Down revision: 021
Adds correlation columns to tasks/analysis_jobs/render_outputs and creates the
clipping render preview index.
"""

from alembic import op
import sqlalchemy as sa

revision = "022"
down_revision = "021"
branch_labels = None
depends_on = None


def upgrade():
    # 1) Task correlation columns: link FLO tasks to clipping jobs and outputs.
    with op.batch_alter_table("tasks", schema=None) as batch:
        batch.add_column(sa.Column("clipping_job_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("clipping_render_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("clipping_stage", sa.String(50), nullable=True))
        batch.add_column(sa.Column("clipping_asset_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("clipping_candidate_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("max_retries", sa.Integer(), nullable=False, server_default="3"))
        batch.add_column(sa.Column("next_retry_at", sa.DateTime(), nullable=True))
    op.create_index("ix_tasks_clipping_job_id", "tasks", ["clipping_job_id"])
    op.create_index("ix_tasks_clipping_stage", "tasks", ["clipping_stage"])

    # 2) Analysis jobs: link to originating FLO task and record stage progress.
    with op.batch_alter_table("analysis_jobs", schema=None) as batch:
        batch.add_column(sa.Column("task_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("progress", sa.Integer(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("started_at", sa.DateTime(), nullable=True))
        batch.add_column(sa.Column("completed_at", sa.DateTime(), nullable=True))
    op.create_index("ix_analysis_jobs_task_id", "analysis_jobs", ["task_id"])

    # 3) Render outputs: link to originating FLO task for traceability.
    with op.batch_alter_table("render_outputs", schema=None) as batch:
        batch.add_column(sa.Column("task_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("qa_status", sa.String(20), nullable=True))
        batch.add_column(sa.Column("qa_score", sa.Float(), nullable=True))
        batch.add_column(sa.Column("approved", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("approved_by", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("approved_at", sa.DateTime(), nullable=True))
    op.create_index("ix_render_outputs_task_id", "render_outputs", ["task_id"])


def downgrade():
    with op.batch_alter_table("render_outputs", schema=None) as batch:
        batch.drop_column("approved_at")
        batch.drop_column("approved_by")
        batch.drop_column("approved")
        batch.drop_column("qa_score")
        batch.drop_column("qa_status")
        batch.drop_column("task_id")
    op.drop_index("ix_render_outputs_task_id", table_name="render_outputs")

    with op.batch_alter_table("analysis_jobs", schema=None) as batch:
        batch.drop_column("completed_at")
        batch.drop_column("started_at")
        batch.drop_column("progress")
        batch.drop_column("task_id")
    op.drop_index("ix_analysis_jobs_task_id", table_name="analysis_jobs")

    with op.batch_alter_table("tasks", schema=None) as batch:
        batch.drop_column("next_retry_at")
        batch.drop_column("max_retries")
        batch.drop_column("retry_count")
        batch.drop_column("clipping_candidate_id")
        batch.drop_column("clipping_asset_id")
        batch.drop_column("clipping_stage")
        batch.drop_column("clipping_render_id")
        batch.drop_column("clipping_job_id")
    op.drop_index("ix_tasks_clipping_stage", table_name="tasks")
    op.drop_index("ix_tasks_clipping_job_id", table_name="tasks")