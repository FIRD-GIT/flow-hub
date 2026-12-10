"""Add AlgoBars paper-trade metadata and persisted risk controls."""
from alembic import op
import sqlalchemy as sa


revision = "027"
down_revision = "026"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_risk_config",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("risk_pct", sa.Float(), nullable=False),
        sa.Column("starting_balance", sa.Float(), nullable=False),
        sa.Column("max_daily_losses", sa.Integer(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.add_column("paper_trades", sa.Column("requested_target", sa.Float(), nullable=True))
    op.add_column(
        "paper_trades",
        sa.Column("contract_multiplier", sa.Float(), nullable=False, server_default="1.0"),
    )
    op.add_column("paper_trades", sa.Column("risk_pct", sa.Float(), nullable=True))
    op.add_column("paper_trades", sa.Column("risk_amount", sa.Float(), nullable=True))
    op.add_column("paper_trades", sa.Column("macro_bias", sa.String(20), nullable=True))
    op.add_column("paper_trades", sa.Column("timeframe", sa.String(20), nullable=True))
    op.add_column("paper_trades", sa.Column("source_setup", sa.String(50), nullable=True))
    op.add_column("paper_trades", sa.Column("source_event_id", sa.String(64), nullable=True))
    op.add_column(
        "paper_trades",
        sa.Column("prop_eligible", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "paper_trades",
        sa.Column("prop_tag", sa.String(100), nullable=False, server_default="TAKE TRADE"),
    )

    op.drop_index("uq_paper_trades_active_strategy", table_name="paper_trades")
    op.create_index(
        "uq_paper_trades_source_event_id",
        "paper_trades",
        ["source_event_id"],
        unique=True,
    )
    op.create_index(
        "ix_paper_trades_exit_timestamp",
        "paper_trades",
        ["exit_timestamp"],
    )


def downgrade():
    op.drop_index("ix_paper_trades_exit_timestamp", table_name="paper_trades")
    op.drop_index("uq_paper_trades_source_event_id", table_name="paper_trades")
    op.create_index(
        "uq_paper_trades_active_strategy",
        "paper_trades",
        ["strategy_name"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'open')"),
    )
    op.drop_column("paper_trades", "prop_tag")
    op.drop_column("paper_trades", "prop_eligible")
    op.drop_column("paper_trades", "source_event_id")
    op.drop_column("paper_trades", "source_setup")
    op.drop_column("paper_trades", "timeframe")
    op.drop_column("paper_trades", "macro_bias")
    op.drop_column("paper_trades", "risk_amount")
    op.drop_column("paper_trades", "risk_pct")
    op.drop_column("paper_trades", "contract_multiplier")
    op.drop_column("paper_trades", "requested_target")
    op.drop_table("paper_risk_config")
