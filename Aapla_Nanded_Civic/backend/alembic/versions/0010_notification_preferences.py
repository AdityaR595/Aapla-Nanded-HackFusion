"""Citizen-controlled notification preferences and trace ordering."""
from alembic import op
import sqlalchemy as sa
revision="0010"
down_revision="0009"
branch_labels=None
depends_on=None
def upgrade():
    op.add_column("demo_dataset_manifest",sa.Column("source",sa.String(32),nullable=False,server_default="SYNTHETIC_DEMO"))
    op.add_column("users",sa.Column("notify_whatsapp",sa.Boolean(),nullable=False,server_default=sa.false()))
    op.add_column("users",sa.Column("notify_email",sa.Boolean(),nullable=False,server_default=sa.false()))
    op.add_column("users",sa.Column("notification_email_verified",sa.String(180)))
    with op.batch_alter_table("agent_runs",recreate="always" if op.get_bind().dialect.name=="sqlite" else "auto") as b:
        b.add_column(sa.Column("created_at",sa.DateTime(timezone=True),nullable=False,server_default=sa.func.now()))
def downgrade():
    op.drop_column("demo_dataset_manifest","source")
    op.drop_column("agent_runs","created_at")
    for col in ("notify_whatsapp","notify_email","notification_email_verified"):op.drop_column("users",col)
