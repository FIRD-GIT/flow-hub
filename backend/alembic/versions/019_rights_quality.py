"""Add source rights metadata and render quality checks."""

from alembic import op
import sqlalchemy as sa

revision = "019"
down_revision = "018"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.add_column(sa.Column("rights_status", sa.String(30), nullable=False, server_default="unknown"))
        batch_op.add_column(sa.Column("rights_holder", sa.String(255), nullable=True))
        batch_op.add_column(sa.Column("permission_reference", sa.String(1000), nullable=True))
        batch_op.add_column(sa.Column("retention_policy", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("retention_until", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("rights_notes", sa.Text(), nullable=True))
    op.create_table(
        "render_quality_checks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("render_output_id", sa.Integer(), nullable=False),
        sa.Column("check_name", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("measured_value", sa.String(255), nullable=True),
        sa.Column("message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["render_output_id"], ["render_outputs.id"], ondelete="CASCADE"),
    )
    op.create_index("ix_render_quality_checks_id", "render_quality_checks", ["id"], unique=False)
    op.create_index("ix_render_quality_checks_render_output_id", "render_quality_checks", ["render_output_id"], unique=False)


def downgrade():
    op.drop_table("render_quality_checks")
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.drop_column("rights_notes")
        batch_op.drop_column("retention_until")
        batch_op.drop_column("retention_policy")
        batch_op.drop_column("permission_reference")
        batch_op.drop_column("rights_holder")
        batch_op.drop_column("rights_status")
