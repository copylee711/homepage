"""Account workspace preferences and session-bound browser trust."""
import sqlalchemy as sa
from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = depends_on = None


def upgrade():
    op.add_column("user", sa.Column("dashboard", sa.JSON(), nullable=True))
    op.add_column("user_session", sa.Column("browser", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("user_session", "browser")
    op.drop_column("user", "dashboard")
