"""SyncBoard relay logins: pending device codes and revocable app tokens."""
import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "syncboard_link",
        sa.Column("device_hash", sa.String(), primary_key=True),
        sa.Column("user_code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), nullable=False, server_default=""),
        sa.Column("denied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("expires_at", sa.Float(), nullable=False),
    )
    op.create_index("ix_syncboard_link_user_code", "syncboard_link", ["user_code"], unique=True)
    op.create_table(
        "syncboard_token",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("user_id", sa.String(), sa.ForeignKey("user.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("created_at", sa.Float(), nullable=False),
        sa.Column("last_used", sa.Float(), nullable=False),
    )
    op.create_index("ix_syncboard_token_token_hash", "syncboard_token", ["token_hash"], unique=True)
    op.create_index("ix_syncboard_token_user_id", "syncboard_token", ["user_id"])


def downgrade():
    op.drop_table("syncboard_token")
    op.drop_table("syncboard_link")
