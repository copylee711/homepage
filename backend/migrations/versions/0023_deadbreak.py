"""Versioned account progress for Deadbreak."""
import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "deadbreak_save",
        sa.Column("user_id", sa.String(), primary_key=True),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("progress", sa.JSON(), nullable=False),
    )


def downgrade():
    op.drop_table("deadbreak_save")
