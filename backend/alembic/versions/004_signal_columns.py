"""Add strategy_name and reasons to Signal.

Revision ID: 004
Revises: 003
depends_on: 003
"""
from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("signals", sa.Column("strategy_name", sa.String(50), nullable=True))
    op.add_column("signals", sa.Column("reasons", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("signals", "reasons")
    op.drop_column("signals", "strategy_name")
