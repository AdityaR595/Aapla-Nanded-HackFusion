"""Case operations, independent agent switches and private processing receipts."""
from alembic import op
import sqlalchemy as sa

revision = "0013"
down_revision = "0012"

def upgrade():
    op.add_column("grievances", sa.Column("operations",sa.JSON))
    op.create_table("agent_switch",sa.Column("name",sa.String(32),primary_key=True),sa.Column("enabled",sa.Boolean,nullable=False))
    op.create_table("processing_receipt",sa.Column("id",sa.Integer,primary_key=True),
        sa.Column("owner",sa.Integer,sa.ForeignKey("users.id"),nullable=False),
        sa.Column("purpose",sa.String(200),nullable=False),sa.Column("at",sa.DateTime,nullable=False,server_default=sa.func.now()))

def downgrade():
    op.drop_table("processing_receipt")
    op.drop_table("agent_switch")
    op.drop_column("grievances","operations")
