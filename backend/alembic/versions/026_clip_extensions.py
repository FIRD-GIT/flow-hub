"""Create persistent live-stream watchers and Postiz schedules."""
from alembic import op
import sqlalchemy as sa


revision = "026"
down_revision = "025"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "postiz_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "publication_request_id",
            sa.Integer(),
            sa.ForeignKey("publication_requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "render_output_id",
            sa.Integer(),
            sa.ForeignKey("render_outputs.id"),
            nullable=False,
        ),
        sa.Column("integration_id", sa.String(), nullable=False),
        sa.Column("postiz_post_id", sa.String(), nullable=True, unique=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(), nullable=False, server_default="submitting"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "publication_request_id", name="uq_postiz_schedule_publication"
        ),
        sa.UniqueConstraint(
            "render_output_id", "integration_id",
            name="uq_postiz_schedule_render_integration",
        ),
    )
    op.create_table(
        "clip_stream_watchers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("channel_url", sa.String(), nullable=False),
        sa.Column("channel_name", sa.String(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("status", sa.String(), nullable=False, server_default="offline"),
        sa.Column("current_stream_id", sa.String(), nullable=True),
        sa.Column("current_title", sa.String(), nullable=True),
        sa.Column("rights_holder", sa.String(), nullable=True),
        sa.Column("permission_reference", sa.String(), nullable=True),
        sa.Column("started_at", sa.DateTime(), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(), nullable=True),
        sa.Column("offline_checks", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint(
            "channel_url", name="uq_clip_stream_watcher_channel_url"
        ),
    )


def downgrade():
    op.drop_table("clip_stream_watchers")
    op.drop_table("postiz_schedules")
