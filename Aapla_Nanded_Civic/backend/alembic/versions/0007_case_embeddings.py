"""Portable versioned case vectors; use pgvector cosine when extension available."""
from alembic import op
import sqlalchemy as sa
revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("demo_case_embeddings",
        sa.Column("grievance_id",sa.String(64),sa.ForeignKey("demo_historical_cases.grievance_id",ondelete="CASCADE"),primary_key=True),
        sa.Column("model_version",sa.String(64),nullable=False),
        sa.Column("fingerprint",sa.String(64),nullable=False),
        sa.Column("embedding",sa.JSON(),nullable=False))
    conn=op.get_bind()
    if conn.dialect.name=="postgresql" and conn.execute(sa.text("SELECT EXISTS (SELECT 1 FROM pg_available_extensions WHERE name='vector')")).scalar():
        # Authorized migration role is required. On plain PG no extension is assumed.
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
def downgrade():
    op.drop_table("demo_case_embeddings")
    # Extension can be shared by other application schemas; do not drop it.
