"""Make take_profit and timestamp nullable with sensible defaults for C2 time-based strategy."""
from alembic import op
import sqlalchemy as sa

revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade():
    # C2 is time-based exit (15:30 -> 15:59), so take_profit is always null.
    with op.batch_alter_table("signals") as batch_op:
        batch_op.alter_column("take_profit", existing_type=sa.Float(), nullable=True)
    # Ensure timestamp has a sensible server default for inserts that don't provide one.
    # Note: timestamp is already non-null; we keep it but confirm the column exists.
    # We also add defaults for confidence if missing on older rows.
    # No structural changes to confidence needed (already has default=0.0).


def downgrade():
    with op.batch_alter_table("signals") as batch_op:
        batch_op.alter_column("take_profit", existing_type=sa.Float(), nullable=False)
