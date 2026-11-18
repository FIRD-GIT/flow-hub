from alembic import op
import sqlalchemy as sa

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade():
    # Add strategy_name if missing
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = [c["name"] for c in inspector.get_columns("signals")]
    if "strategy_name" not in columns:
        op.add_column("signals", sa.Column("strategy_name", sa.String(50), nullable=True))
    if "reasons" not in columns:
        # JSON column for structured reasons list
        op.add_column("signals", sa.Column("reasons", sa.JSON(), nullable=True))


def downgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = [c["name"] for c in inspector.get_columns("signals")]
    if "reasons" in columns:
        op.drop_column("signals", "reasons")
    if "strategy_name" in columns:
        op.drop_column("signals", "strategy_name")
