"""Operational query indexes and reviewable citizen privacy requests."""
from alembic import op
import sqlalchemy as sa
revision="0011"
down_revision="0010"
branch_labels=None
depends_on=None
def upgrade():
    op.create_table("privacy_requests",sa.Column("id",sa.String(36),primary_key=True),
        sa.Column("owner_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("purpose",sa.String(32),nullable=False),
        sa.Column("state",sa.String(24),nullable=False,server_default="open"),
        sa.Column("note",sa.Text(),nullable=False),sa.Column("decision",sa.Text()),
        sa.Column("reviewer_id",sa.Integer(),sa.ForeignKey("users.id")),
        sa.Column("created_at",sa.DateTime(timezone=True),server_default=sa.func.now(),nullable=False),
        sa.Column("reviewed_at",sa.DateTime(timezone=True)))
    op.create_index("ix_privacy_requests_owner_id","privacy_requests",["owner_id","id"])
    op.create_index("ix_grievances_dept_ward_status","grievances",["department_id","ward","status","id"])
    op.create_index("ix_action_deliveries_due","action_deliveries",["state","next_attempt_at","id"])
    op.create_index("ix_civic_sessions_expiry","civic_sessions",["expires_at"])
def downgrade():
    op.drop_index("ix_civic_sessions_expiry",table_name="civic_sessions")
    op.drop_index("ix_action_deliveries_due",table_name="action_deliveries")
    op.drop_index("ix_grievances_dept_ward_status",table_name="grievances")
    op.drop_table("privacy_requests")
