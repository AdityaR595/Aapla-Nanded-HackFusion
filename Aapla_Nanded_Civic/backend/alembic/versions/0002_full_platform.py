"""Add users, otp_codes, ai_audit_logs, and AI/GIS columns to grievances."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("departments", sa.Column("sla_hours", sa.Integer(), nullable=False, server_default="48"))

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_code", sa.String(64), nullable=False, unique=True),
        sa.Column("username", sa.String(80), nullable=False, unique=True),
        sa.Column("full_name", sa.String(150), nullable=False),
        sa.Column("email", sa.String(180), unique=True),
        sa.Column("phone", sa.String(32), unique=True),
        sa.Column("password_hash", sa.String(255)),
        sa.Column("role", sa.String(32), nullable=False, server_default="citizen"),
        sa.Column("department_name", sa.String(200)),
        sa.Column("ward", sa.String(150)),
        sa.Column("language", sa.String(16), nullable=False, server_default="mr"),
        sa.Column("auth_provider", sa.String(40), nullable=False, server_default="username_password"),
        sa.Column("firebase_uid", sa.String(128), unique=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "otp_codes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("phone", sa.String(32), nullable=False),
        sa.Column("code_hash", sa.String(255), nullable=False),
        sa.Column("purpose", sa.String(32), nullable=False, server_default="login"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_used", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "ai_audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("log_code", sa.String(40), nullable=False, unique=True),
        sa.Column("grievance_code", sa.String(80), nullable=False),
        sa.Column("agent", sa.String(120), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("human_approval", sa.String(120), nullable=False),
        sa.Column("actor", sa.String(150), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    new_cols = [
        ("incident_id", sa.String(80)),
        ("linked_count", sa.Integer()),
        ("language", sa.String(32)),
        ("category", sa.String(120)),
        ("priority", sa.String(32)),
        ("ward", sa.String(150)),
        ("address", sa.String(300)),
        ("latitude", sa.Float()),
        ("longitude", sa.Float()),
        ("citizen_id", sa.Integer()),
        ("citizen_name", sa.String(150)),
        ("assigned_worker_id", sa.Integer()),
        ("assigned_worker_name", sa.String(150)),
        ("work_order_id", sa.String(64)),
        ("work_order_instructions", sa.Text()),
        ("before_photo", sa.Text()),
        ("after_photo", sa.Text()),
        ("worker_remarks", sa.Text()),
        ("sla_deadline", sa.DateTime(timezone=True)),
        ("sla_risk_score", sa.Integer()),
        ("is_sensitive", sa.Boolean()),
        ("ai_confidence", sa.Float()),
        ("ai_reason", sa.Text()),
        ("similar_cases_count", sa.Integer()),
        ("duplicate_group_json", sa.Text()),
        ("human_override", sa.Boolean()),
        ("citizen_rating", sa.Integer()),
        ("citizen_feedback", sa.Text()),
        ("timeline_json", sa.Text()),
    ]
    for col_name, col_type in new_cols:
        op.add_column("grievances", sa.Column(col_name, col_type, nullable=True))


def downgrade():
    op.drop_table("ai_audit_logs")
    op.drop_table("otp_codes")
    op.drop_table("users")
    op.drop_column("departments", "sla_hours")
