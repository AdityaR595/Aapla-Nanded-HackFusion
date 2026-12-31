"""Live policy versions and private typed follow-up answers."""
from alembic import op
import sqlalchemy as sa

revision = "0012"
down_revision = "0011"


def upgrade():
    op.create_table("policy_releases",
        sa.Column("version", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("snapshot", sa.JSON, nullable=False),
        sa.Column("changes", sa.JSON, nullable=False),
        sa.Column("actor", sa.String(64), nullable=False),
        sa.Column("activated_at", sa.DateTime, server_default=sa.func.now(), nullable=False))
    op.add_column("grievances", sa.Column("policy_answers", sa.JSON, nullable=True))


def downgrade():
    op.drop_column("grievances", "policy_answers")
    op.drop_table("policy_releases")

