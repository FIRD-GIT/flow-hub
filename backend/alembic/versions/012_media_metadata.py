"""Persist extracted media container and codec metadata."""

from alembic import op
import sqlalchemy as sa

revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.add_column(sa.Column("container", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("audio_codec", sa.String(100), nullable=True))
        batch_op.add_column(sa.Column("video_codec", sa.String(100), nullable=True))


def downgrade():
    with op.batch_alter_table("media_assets") as batch_op:
        batch_op.drop_column("video_codec")
        batch_op.drop_column("audio_codec")
        batch_op.drop_column("container")
