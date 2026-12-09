"""Persist sourced macro observations, events, and research briefs."""

from alembic import op
import sqlalchemy as sa


revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "macro_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("series", sa.String(length=255), nullable=False),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("unit", sa.String(length=50), nullable=True),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("quality", sa.String(length=50), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.UniqueConstraint(
            "source", "series", "observed_at",
            name="uq_macro_observation_source_series_time",
        ),
    )
    op.create_index("ix_macro_observations_id", "macro_observations", ["id"])
    op.create_index("ix_macro_observations_source", "macro_observations", ["source"])
    op.create_index(
        "ix_macro_observations_observed_at", "macro_observations", ["observed_at"]
    )

    op.create_table(
        "macro_calendar_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source", sa.String(length=50), nullable=False),
        sa.Column("external_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("country", sa.String(length=10), nullable=True),
        sa.Column("impact", sa.String(length=30), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_date", sa.String(length=10), nullable=False),
        sa.Column("scheduled_time", sa.String(length=30), nullable=True),
        sa.Column("actual", sa.String(length=100), nullable=True),
        sa.Column("forecast", sa.String(length=100), nullable=True),
        sa.Column("previous", sa.String(length=100), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_url", sa.String(length=500), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=True),
        sa.UniqueConstraint("source", "external_id", name="uq_macro_calendar_source_external"),
    )
    op.create_index("ix_macro_calendar_events_id", "macro_calendar_events", ["id"])
    op.create_index("ix_macro_calendar_events_source", "macro_calendar_events", ["source"])
    op.create_index(
        "ix_macro_calendar_events_scheduled_at",
        "macro_calendar_events",
        ["scheduled_at"],
    )

    op.create_table(
        "macro_source_status",
        sa.Column("source", sa.String(length=50), primary_key=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("succeeded_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("records_count", sa.Integer(), nullable=False),
        sa.Column("error_code", sa.String(length=50), nullable=True),
    )

    op.create_table(
        "macro_briefs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("bias", sa.String(length=20), nullable=False),
        sa.Column("regime", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("missing_inputs", sa.JSON(), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.String(length=150), nullable=False),
        sa.Column("trigger_levels", sa.JSON(), nullable=True),
        sa.Column("invalidation", sa.Text(), nullable=True),
        sa.Column("actionable", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_macro_briefs_id", "macro_briefs", ["id"])
    op.create_index("ix_macro_briefs_symbol", "macro_briefs", ["symbol"])
    op.create_index("ix_macro_briefs_generated_at", "macro_briefs", ["generated_at"])


def downgrade():
    op.drop_index("ix_macro_briefs_generated_at", table_name="macro_briefs")
    op.drop_index("ix_macro_briefs_symbol", table_name="macro_briefs")
    op.drop_index("ix_macro_briefs_id", table_name="macro_briefs")
    op.drop_table("macro_briefs")
    op.drop_table("macro_source_status")
    op.drop_index(
        "ix_macro_calendar_events_scheduled_at", table_name="macro_calendar_events"
    )
    op.drop_index("ix_macro_calendar_events_source", table_name="macro_calendar_events")
    op.drop_index("ix_macro_calendar_events_id", table_name="macro_calendar_events")
    op.drop_table("macro_calendar_events")
    op.drop_index(
        "ix_macro_observations_observed_at", table_name="macro_observations"
    )
    op.drop_index("ix_macro_observations_source", table_name="macro_observations")
    op.drop_index("ix_macro_observations_id", table_name="macro_observations")
    op.drop_table("macro_observations")
