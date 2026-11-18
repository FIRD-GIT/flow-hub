"""Add live/source and publication-preparation capability records."""

from alembic import op
import sqlalchemy as sa

revision = "020"
down_revision = "019"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.add_column(sa.Column("source_type", sa.String(30), nullable=False, server_default="recorded"))
        batch_op.add_column(sa.Column("source_url", sa.String(2000), nullable=True))
    op.create_table(
        "publication_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("render_output_id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.String(100), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="prepared"),
        sa.Column("title", sa.String(500), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("approval_reference", sa.String(1000), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["render_output_id"], ["render_outputs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_publication_requests_id", "publication_requests", ["id"], unique=False)
    op.create_index("ix_publication_requests_render_output_id", "publication_requests", ["render_output_id"], unique=False)


def downgrade():
    op.drop_table("publication_requests")
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.drop_column("source_url")
        batch_op.drop_column("source_type")
