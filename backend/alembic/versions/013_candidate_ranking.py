"""Add explainable candidate ranking fields."""

from alembic import op
import sqlalchemy as sa

revision = "013"
down_revision = "012"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("clip_candidates") as batch_op:
        batch_op.add_column(sa.Column("score", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("score_reasons", sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table("clip_candidates") as batch_op:
        batch_op.drop_column("score_reasons")
        batch_op.drop_column("score")
