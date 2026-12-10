"""
ayurvedic intake: patients.prakriti, consultations.intake_data, new prescriptions schema

- patients.prakriti: permanent birth-constitution baseline
- consultations.intake_data: JSONB per-consultation structured intake
  (vitals, vikriti, ashtavidha pariksha, assessment, panchakarma notes)
- prescriptions: replaced dosage/food_timing schema with
  aushadha_kala (medication timing) + anupana (vehicle/adjuvant)

Revision ID: 020_intake_and_prescriptions
Revises: 019_appointment_session
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '020_intake_and_prescriptions'
down_revision = '019_appointment_session'
branch_labels = None
depends_on = None


def upgrade():
    # Patient-level permanent constitution
    op.add_column('patients', sa.Column('prakriti', sa.String(length=50), nullable=True))

    # Per-consultation structured intake payload
    op.add_column('consultations', sa.Column('intake_data', postgresql.JSONB(astext_type=sa.Text()), nullable=True))

    # Replace prescriptions table with Ayurvedic schema
    op.drop_table('prescriptions')
    op.create_table(
        'prescriptions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('consultation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('consultations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('doctor_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('doctors.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('aushadha_kala', sa.String(length=50), nullable=True),
        sa.Column('anupana', sa.String(length=100), nullable=True),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )


def downgrade():
    op.drop_table('prescriptions')
    op.create_table(
        'prescriptions',
        sa.Column('id', postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column('consultation_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('consultations.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('patient_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('doctor_id', postgresql.UUID(as_uuid=True), sa.ForeignKey('doctors.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('name', sa.String(length=255), nullable=False),
        sa.Column('morning_dosage', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('afternoon_dosage', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('night_dosage', sa.Integer(), nullable=False, server_default='0'),
        sa.Column('food_timing', sa.String(length=50), nullable=False),
        sa.Column('notes', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )
    op.drop_column('consultations', 'intake_data')
    op.drop_column('patients', 'prakriti')
