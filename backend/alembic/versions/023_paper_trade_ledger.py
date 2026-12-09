"""Add persistent paper-trade accounting tables."""
from alembic import op
import sqlalchemy as sa


revision = "023"
down_revision = "022"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_trades",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("signal_id", sa.Integer(), sa.ForeignKey("signals.id"), nullable=True),
        sa.Column("strategy_name", sa.String(50), nullable=False),
        sa.Column("symbol", sa.String(50), nullable=False),
        sa.Column("side", sa.String(10), nullable=False),
        sa.Column("requested_entry", sa.Float(), nullable=False),
        sa.Column("actual_fill", sa.Float(), nullable=True),
        sa.Column("fill_timestamp", sa.DateTime(), nullable=True),
        sa.Column("requested_stop", sa.Float(), nullable=False),
        sa.Column("size", sa.Float(), nullable=False),
        sa.Column("order_id", sa.String(100), nullable=True),
        sa.Column("broker_trade_id", sa.String(100), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("exit_price", sa.Float(), nullable=True),
        sa.Column("exit_timestamp", sa.DateTime(), nullable=True),
        sa.Column("exit_reason", sa.String(30), nullable=True),
        sa.Column("gross_pnl", sa.Float(), nullable=True),
        sa.Column("financing", sa.Float(), nullable=True),
        sa.Column("commission", sa.Float(), nullable=True),
        sa.Column("guaranteed_execution_fee", sa.Float(), nullable=True),
        sa.Column("net_pnl", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now()),
    )
    op.create_index("ix_paper_trades_status", "paper_trades", ["status"])
    op.create_index(
        "uq_paper_trades_signal_id", "paper_trades", ["signal_id"], unique=True
    )
    op.create_index(
        "uq_paper_trades_broker_trade_id", "paper_trades", ["broker_trade_id"], unique=True
    )
    op.create_index(
        "uq_paper_trades_active_strategy",
        "paper_trades",
        ["strategy_name"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'open')"),
    )


def downgrade():
    op.drop_index("uq_paper_trades_active_strategy", table_name="paper_trades")
    op.drop_index("uq_paper_trades_broker_trade_id", table_name="paper_trades")
    op.drop_index("uq_paper_trades_signal_id", table_name="paper_trades")
    op.drop_index("ix_paper_trades_status", table_name="paper_trades")
    op.drop_table("paper_trades")
