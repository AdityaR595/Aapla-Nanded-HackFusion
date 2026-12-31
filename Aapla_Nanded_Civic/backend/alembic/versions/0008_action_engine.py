"""Transactional case actions, inbox, mock outbox, escalations and synthetic trace shares."""
from alembic import op
import sqlalchemy as sa
revision="0008"
down_revision="0007"
branch_labels=None
depends_on=None

def ts(name,nullable=True,default=None):
    return sa.Column(name,sa.DateTime(timezone=True),nullable=nullable,server_default=default)
def created():return ts("created_at",False,sa.func.now())
def sid(name="id",primary=True):return sa.Column(name,sa.String(36),primary_key=primary,nullable=False)
def fk(name,table,typ=sa.Integer,nullable=False):return sa.Column(name,typ(),sa.ForeignKey(table+".id"),nullable=nullable)
def upgrade():
    op.create_table("case_actions",sid(),sa.Column("event_key",sa.String(64),unique=True,nullable=False),
        fk("grievance_id","grievances"),fk("department_id","departments"),sa.Column("kind",sa.String(48),nullable=False),
        sa.Column("case_status",sa.String(100),nullable=False),sa.Column("actor",sa.String(24),nullable=False),created())
    op.create_index("ix_case_actions_grievance_id","case_actions",["grievance_id"])
    op.create_table("case_notifications",sid(),fk("action_id","case_actions",lambda:sa.String(36)),
        fk("recipient_id","users"),ts("read_at"),created(),sa.UniqueConstraint("action_id","recipient_id",name="uq_case_notification_recipient"))
    for col in ("action_id","recipient_id"):op.create_index("ix_case_notifications_"+col,"case_notifications",[col])
    op.create_table("action_deliveries",sid(),sa.Column("delivery_key",sa.String(64),unique=True,nullable=False),
        fk("action_id","case_actions",lambda:sa.String(36)),fk("notification_id","case_notifications",lambda:sa.String(36),True),
        sa.Column("channel",sa.String(24),nullable=False),sa.Column("destination",sa.String(160),nullable=False),
        sa.Column("state",sa.String(24),nullable=False),sa.Column("attempts",sa.Integer,nullable=False,server_default="0"),
        ts("next_attempt_at",False,sa.func.now()),sa.Column("last_error",sa.String(100)),created(),ts("completed_at"))
    for col in ("action_id","state"):op.create_index("ix_action_deliveries_"+col,"action_deliveries",[col])
    op.create_table("mock_delivery_receipts",sa.Column("delivery_id",sa.String(36),sa.ForeignKey("action_deliveries.id"),primary_key=True),
        sa.Column("channel",sa.String(24),nullable=False),sa.Column("destination",sa.String(160),nullable=False),
        sa.Column("payload",sa.JSON,nullable=False),created())
    op.create_table("case_escalations",sid(),fk("grievance_id","grievances"),fk("action_id","case_actions",lambda:sa.String(36)),
        sa.Column("reason",sa.String(48),nullable=False),sa.Column("cycle",sa.Integer,nullable=False),
        sa.Column("state",sa.String(24),nullable=False),fk("acknowledged_by","users",nullable=True),ts("acknowledged_at"),ts("resolved_at"),
        created(),sa.UniqueConstraint("grievance_id","reason","cycle",name="uq_case_escalation_cycle"))
    for col in ("grievance_id","state"):op.create_index("ix_case_escalations_"+col,"case_escalations",[col])
    op.create_table("demo_trace_shares",sa.Column("token_hash",sa.String(64),primary_key=True),fk("owner_id","users"),
        sa.Column("snapshot",sa.JSON,nullable=False),ts("expires_at",False),created())
    op.create_index("ix_demo_trace_shares_owner_id","demo_trace_shares",["owner_id"])
def downgrade():
    for name in ("demo_trace_shares","case_escalations","mock_delivery_receipts","action_deliveries","case_notifications","case_actions"):
        op.drop_table(name)
