"""Persist daily paper-account starting NAV."""
from alembic import op
import sqlalchemy as sa


revision = "024"
down_revision = "023"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_account_days",
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("starting_nav", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("paper_account_days")
