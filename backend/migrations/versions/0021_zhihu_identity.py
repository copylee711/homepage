"""知乎登录绑定；不改动已有账户与会话。"""
import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = depends_on = None


def upgrade():
    op.create_table(
        "zhihu_identity",
        sa.Column("zhihu_id", sa.String(), primary_key=True),
        sa.Column("user_id", sa.String(), sa.ForeignKey("user.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("avatar", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.String(), nullable=False),
    )
    op.create_index("ix_zhihu_identity_user_id", "zhihu_identity", ["user_id"], unique=True)


def downgrade():
    op.drop_table("zhihu_identity")
