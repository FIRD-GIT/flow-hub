"""Add model tables that were previously created only by create_all."""

from alembic import op
import sqlalchemy as sa

revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())

    if "opportunities" not in tables:
        op.create_table(
            "opportunities",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company", sa.String(255), nullable=False),
            sa.Column("title", sa.String(500), nullable=False),
            sa.Column("url", sa.String(1000), nullable=True),
            sa.Column("source", sa.String(100), nullable=False),
            sa.Column("external_id", sa.String(255), nullable=False),
            sa.Column("location", sa.String(255), nullable=True),
            sa.Column("department", sa.String(255), nullable=True),
            sa.Column("posted_at", sa.DateTime(), nullable=True),
            sa.Column("discovered_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.Column("match_reason", sa.Text(), nullable=True),
            sa.Column("status", sa.String(50), default="new", nullable=False),
            sa.Column("raw_description", sa.Text(), nullable=True),
            sa.UniqueConstraint(
                "source",
                "external_id",
                name="uq_opportunity_source_external_id",
            ),
        )
        op.create_index("ix_opportunities_id", "opportunities", ["id"], unique=False)

    if "email_updates" not in tables:
        op.create_table(
            "email_updates",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("job_id", sa.Integer(), nullable=True),
            sa.Column("message_id", sa.String(255), nullable=False),
            sa.Column("thread_id", sa.String(255), nullable=True),
            sa.Column("sender", sa.String(500), nullable=True),
            sa.Column("subject", sa.String(1000), nullable=True),
            sa.Column("received_at", sa.DateTime(), nullable=True),
            sa.Column("detected_category", sa.String(50), nullable=False),
            sa.Column("proposed_status", sa.String(50), nullable=True),
            sa.Column("confidence", sa.String(10), nullable=True),
            sa.Column("rationale", sa.Text(), nullable=True),
            sa.Column("review_status", sa.String(50), default="pending", nullable=False),
            sa.Column("body_excerpt", sa.Text(), nullable=True),
            sa.Column("discovered_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["job_id"], ["jobs.id"]),
            sa.UniqueConstraint("message_id", name="uq_email_update_message_id"),
        )
        op.create_index("ix_email_updates_id", "email_updates", ["id"], unique=False)
        op.create_index("ix_email_updates_job_id", "email_updates", ["job_id"], unique=False)
        op.create_index("ix_email_updates_message_id", "email_updates", ["message_id"], unique=False)


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "email_updates" in inspector.get_table_names():
        op.drop_table("email_updates")
    if "opportunities" in inspector.get_table_names():
        op.drop_table("opportunities")
