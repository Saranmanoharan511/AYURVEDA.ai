"""
add session column to appointments for in-clinic slot booking

Revision ID: 019_appointment_session
Revises: 018_reports_only_fk
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = '019_appointment_session'
down_revision = '018_reports_only_fk'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        'appointments',
        sa.Column('session', sa.String(length=20), nullable=True)
    )


def downgrade():
    op.drop_column('appointments', 'session')
