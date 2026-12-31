"""DigiLocker identity and hash-chained audit log."""
from alembic import op
import sqlalchemy as sa

revision = "0003"
down_revision = "0002"
branch_labels = depends_on = None


def upgrade():
    with op.batch_alter_table("users") as t:
        t.alter_column("firebase_uid", new_column_name="digilocker_id", existing_type=sa.String(128))
        t.add_column(sa.Column("digilocker_verified", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_users_digilocker_id", "users", ["digilocker_id"], unique=True)
    # Old identifiers are not DigiLocker IDs.
    op.execute("UPDATE users SET digilocker_id = NULL")
    for name in ("prev_hash", "entry_hash"):
        op.add_column("ai_audit_logs", sa.Column(name, sa.String(64), nullable=False, server_default=""))


def downgrade():
    for name in ("entry_hash", "prev_hash"):
        op.drop_column("ai_audit_logs", name)
    op.drop_index("ix_users_digilocker_id", table_name="users")
    with op.batch_alter_table("users") as t:
        t.drop_column("digilocker_verified")
        t.alter_column("digilocker_id", new_column_name="firebase_uid", existing_type=sa.String(128))
