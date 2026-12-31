from alembic import op
import sqlalchemy as sa
revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

def upgrade():
    op.create_table('agent_runs', sa.Column('id', sa.String(36), primary_key=True), sa.Column('owner_id', sa.Integer(), sa.ForeignKey('users.id'), nullable=False), sa.Column('version', sa.Integer(), nullable=False), sa.Column('state', sa.JSON(), nullable=False))
    op.create_index('ix_agent_runs_owner_id', 'agent_runs', ['owner_id'])

def downgrade():
    op.drop_table('agent_runs')
