"""Civic access management and revocable sessions."""
from alembic import op
import sqlalchemy as sa
revision="0009"
down_revision="0008"
branch_labels=None
depends_on=None

def upgrade():
    with op.batch_alter_table("users") as b:
        b.add_column(sa.Column("access_version",sa.Integer(),nullable=False,server_default="0"))
        b.add_column(sa.Column("provider_issuer",sa.String(255)))
        b.add_column(sa.Column("provider_subject",sa.String(36)))
        b.create_unique_constraint("uq_users_provider_subject",["provider_subject"])
        b.add_column(sa.Column("jurisdiction",sa.String(150)))
        b.add_column(sa.Column("can_review_sensitive",sa.Boolean(),nullable=False,server_default=sa.false()))
        b.add_column(sa.Column("adult_attested_at",sa.DateTime(timezone=True)))
        b.add_column(sa.Column("invite_digest",sa.String(64)))
        b.add_column(sa.Column("invite_expires_at",sa.DateTime(timezone=True)))
        b.add_column(sa.Column("approval_reference",sa.String(160)))
    op.create_table("civic_sessions",sa.Column("digest",sa.String(64),primary_key=True),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id"),nullable=False),
        sa.Column("expires_at",sa.DateTime(timezone=True),nullable=False),
        sa.Column("mfa",sa.Boolean(),nullable=False),sa.Column("revoked",sa.Boolean(),nullable=False,server_default=sa.false()))
    op.create_index("ix_civic_sessions_user_id","civic_sessions",["user_id"])
def downgrade():
    op.drop_table("civic_sessions")
    with op.batch_alter_table("users") as b:
        b.drop_constraint("uq_users_provider_subject",type_="unique")
        for c in ("access_version","provider_issuer","provider_subject","jurisdiction","can_review_sensitive","adult_attested_at","invite_digest","invite_expires_at","approval_reference"):
            b.drop_column(c)
