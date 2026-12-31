"""Reconcile legacy migrations with the models and index dashboard queries."""
from alembic import op
import sqlalchemy as sa

revision = "0004"
down_revision = "0003"
branch_labels = depends_on = None

# Historical 0002 allowed NULLs even where the ORM expects a value.
# Unclassified records get zero AI confidence and unknown sensitivity stays private.
DEFAULTS = {
    "linked_count": (sa.Integer(), "1", 1),
    "language": (sa.String(32), "English", "English"),
    "category": (sa.String(120), "General Civic Issue", "General Civic Issue"),
    "priority": (sa.String(32), "Medium", "Medium"),
    "sla_risk_score": (sa.Integer(), "35", 35),
    "is_sensitive": (sa.Boolean(), sa.false(), True),
    "ai_confidence": (sa.Float(), "0", 0.0),
    "similar_cases_count": (sa.Integer(), "0", 0),
    "human_override": (sa.Boolean(), sa.false(), False),
}
INDEXES = (
    ("ix_grievances_citizen_id_id", "grievances", ["citizen_id", "id"]),
    ("ix_grievances_assigned_worker_id_id", "grievances", ["assigned_worker_id", "id"]),
    ("ix_grievances_department_id_id", "grievances", ["department_id", "id"]),
    ("ix_grievances_status_id", "grievances", ["status", "id"]),
    ("ix_grievances_incident_id", "grievances", ["incident_id"]),
    ("ix_ai_audit_logs_grievance_code", "ai_audit_logs", ["grievance_code"]),
    ("ix_otp_codes_phone", "otp_codes", ["phone"]),
    ("ix_users_role", "users", ["role"]),
)


def upgrade():
    # Abort before changing any records if legacy references are invalid.
    connection = op.get_bind()
    for column in ("citizen_id", "assigned_worker_id"):
        orphan = connection.execute(sa.text(
            f"SELECT 1 FROM grievances g WHERE g.{column} IS NOT NULL "
            f"AND NOT EXISTS (SELECT 1 FROM users u WHERE u.id = g.{column}) LIMIT 1"
        )).first()
        if orphan:
            raise RuntimeError(f"Legacy orphaned {column} found; reconcile references before upgrading.")
    grievances = sa.table("grievances", sa.column("status"),
                           *(sa.column(name, typ) for name, (typ, _, _) in DEFAULTS.items()))
    for name, (_, _, value) in DEFAULTS.items():
        op.execute(grievances.update().where(grievances.c[name].is_(None)).values({name: value}))
    op.execute(grievances.update().where(grievances.c.status == "submitted").values(status="Submitted"))
    with op.batch_alter_table("grievances") as batch:
        for name, (typ, default, _) in DEFAULTS.items():
            batch.alter_column(name, existing_type=typ, nullable=False, server_default=default)
        batch.alter_column("status", existing_type=sa.String(100), server_default="Submitted")
        for column in ("citizen_id", "assigned_worker_id"):
            batch.create_foreign_key(f"fk_grievances_{column}", "users", [column], ["id"])
    # PostgreSQL preserved the original firebase_uid UNIQUE constraint on rename.
    # 0003 already created a unique index for digilocker_id, so remove the duplicate.
    if connection.dialect.name == "postgresql":
        for constraint in sa.inspect(connection).get_unique_constraints("users"):
            if constraint["column_names"] == ["digilocker_id"]:
                op.drop_constraint(constraint["name"], "users", type_="unique")
    op.drop_index("ix_grievances_department_id", table_name="grievances")
    for name, table, columns in INDEXES:
        op.create_index(name, table, columns)


def downgrade():
    if op.get_bind().dialect.name == "postgresql":
        op.create_unique_constraint("users_firebase_uid_key", "users", ["digilocker_id"])
    for name, table, _ in reversed(INDEXES):
        op.drop_index(name, table_name=table)
    op.create_index("ix_grievances_department_id", "grievances", ["department_id"])
    with op.batch_alter_table("grievances") as batch:
        for column in ("citizen_id", "assigned_worker_id"):
            batch.drop_constraint(f"fk_grievances_{column}", type_="foreignkey")
        for name, (typ, _, _) in DEFAULTS.items():
            batch.alter_column(name, existing_type=typ, nullable=True, server_default=None)
        batch.alter_column("status", existing_type=sa.String(100), server_default="submitted")
    # Backfilled data is preserved on downgrade.
