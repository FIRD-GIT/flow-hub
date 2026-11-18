"""Add application tracker fields and status compatibility.

Revision ID: 002
Revises: 001
"""
from alembic import op
import sqlalchemy as sa

revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.alter_column("date_applied", existing_type=sa.DateTime(), nullable=True)
        batch_op.add_column(sa.Column("job_url", sa.String(500), nullable=True))
        batch_op.add_column(sa.Column("deadline", sa.DateTime(), nullable=True))
        batch_op.add_column(sa.Column("next_action_at", sa.DateTime(), nullable=True))
    op.execute("UPDATE jobs SET status = 'saved' WHERE status = 'active'")
    op.execute("UPDATE jobs SET status = 'applied' WHERE status = 'pending'")


def downgrade():
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_column("next_action_at")
        batch_op.drop_column("deadline")
        batch_op.drop_column("job_url")
        batch_op.alter_column("date_applied", existing_type=sa.DateTime(), nullable=False)