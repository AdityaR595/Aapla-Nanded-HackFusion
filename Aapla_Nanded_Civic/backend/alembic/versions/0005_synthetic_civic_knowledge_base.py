"""synthetic civic knowledge base

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-27 13:06:50.550051
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa


revision: str = '0005'
down_revision: Union[str, None] = '0004'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('demo_dataset_manifest',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('file_hashes', sa.Text(), nullable=False),
    sa.Column('imported_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    sa.CheckConstraint('id = 1', name='ck_demo_manifest_singleton'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('demo_departments',
    sa.Column('department_id', sa.String(length=32), nullable=False),
    sa.Column('department_name', sa.String(length=200), nullable=False),
    sa.Column('service_scope', sa.Text(), nullable=False),
    sa.Column('jurisdiction_type', sa.String(length=100), nullable=False),
    sa.Column('jurisdiction_mapping', sa.Text(), nullable=False),
    sa.Column('contact_email_demo', sa.String(length=320), nullable=False),
    sa.Column('contact_channel', sa.String(length=200), nullable=False),
    sa.Column('mock_webhook_id', sa.String(length=100), nullable=False),
    sa.Column('notes', sa.Text(), nullable=False),
    sa.PrimaryKeyConstraint('department_id'),
    sa.UniqueConstraint('department_name'),
    sa.UniqueConstraint('mock_webhook_id')
    )
    op.create_table('demo_category_policies',
    sa.Column('category_id', sa.String(length=32), nullable=False),
    sa.Column('category', sa.String(length=200), nullable=False),
    sa.Column('subcategory', sa.String(length=200), nullable=False),
    sa.Column('department_id', sa.String(length=32), nullable=False),
    sa.Column('default_assignee', sa.String(length=240), nullable=False),
    sa.Column('sla_days', sa.Integer(), nullable=False),
    sa.Column('sensitive', sa.Boolean(), nullable=False),
    sa.Column('identity_hiding', sa.Boolean(), nullable=False),
    sa.Column('default_priority', sa.String(length=16), nullable=False),
    sa.Column('auto_resolution_allowed', sa.Boolean(), nullable=False),
    sa.Column('policy_note', sa.Text(), nullable=False),
    sa.CheckConstraint('NOT auto_resolution_allowed OR (NOT sensitive AND NOT identity_hiding)', name='ck_demo_policy_protected'),
    sa.CheckConstraint('sla_days > 0', name='ck_demo_policy_sla'),
    sa.ForeignKeyConstraint(['department_id'], ['demo_departments.department_id'], ),
    sa.PrimaryKeyConstraint('category_id')
    )
    op.create_index(op.f('ix_demo_category_policies_department_id'), 'demo_category_policies', ['department_id'], unique=False)
    op.create_table('demo_jurisdictions',
    sa.Column('department_id', sa.String(length=32), nullable=False),
    sa.Column('taluka', sa.String(length=100), nullable=False),
    sa.Column('taluka_key', sa.String(length=100), nullable=False),
    sa.ForeignKeyConstraint(['department_id'], ['demo_departments.department_id'], ),
    sa.PrimaryKeyConstraint('department_id', 'taluka')
    )
    op.create_index(op.f('ix_demo_jurisdictions_taluka_key'), 'demo_jurisdictions', ['taluka_key'], unique=False)
    op.create_table('demo_historical_cases',
    sa.Column('grievance_id', sa.String(length=64), nullable=False),
    sa.Column('complaint_text', sa.Text(), nullable=False),
    sa.Column('category_id', sa.String(length=32), nullable=False),
    sa.Column('department_id', sa.String(length=32), nullable=False),
    sa.Column('taluka', sa.String(length=100), nullable=False),
    sa.Column('locality', sa.String(length=200), nullable=False),
    sa.Column('submission_date', sa.Date(), nullable=False),
    sa.Column('resolution_date', sa.Date(), nullable=True),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('resolution_text', sa.Text(), nullable=False),
    sa.Column('citizen_feedback', sa.Text(), nullable=False),
    sa.Column('priority', sa.String(length=16), nullable=False),
    sa.Column('sla_days', sa.Integer(), nullable=False),
    sa.Column('sensitive', sa.Boolean(), nullable=False),
    sa.Column('identity_hiding', sa.Boolean(), nullable=False),
    sa.Column('resolution_actor', sa.String(length=32), nullable=False),
    sa.Column('ai_auto_closed', sa.Boolean(), nullable=False),
    sa.CheckConstraint('NOT ai_auto_closed OR (NOT sensitive AND NOT identity_hiding)', name='ck_demo_history_protected'),
    sa.CheckConstraint('resolution_date IS NULL OR resolution_date >= submission_date', name='ck_demo_history_dates'),
    sa.CheckConstraint('sla_days > 0', name='ck_demo_history_sla'),
    sa.ForeignKeyConstraint(['category_id'], ['demo_category_policies.category_id'], ),
    sa.ForeignKeyConstraint(['department_id'], ['demo_departments.department_id'], ),
    sa.PrimaryKeyConstraint('grievance_id')
    )
    op.create_index('ix_demo_history_category_date', 'demo_historical_cases', ['category_id', 'submission_date'], unique=False)
    op.create_index('ix_demo_history_dept_taluka', 'demo_historical_cases', ['department_id', 'taluka'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_demo_history_dept_taluka', table_name='demo_historical_cases')
    op.drop_index('ix_demo_history_category_date', table_name='demo_historical_cases')
    op.drop_table('demo_historical_cases')
    op.drop_index(op.f('ix_demo_jurisdictions_taluka_key'), table_name='demo_jurisdictions')
    op.drop_table('demo_jurisdictions')
    op.drop_index(op.f('ix_demo_category_policies_department_id'), table_name='demo_category_policies')
    op.drop_table('demo_category_policies')
    op.drop_table('demo_departments')
    op.drop_table('demo_dataset_manifest')
