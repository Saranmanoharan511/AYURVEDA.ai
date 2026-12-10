"""
Prescription Model

This module defines the Prescription SQLAlchemy model for the prescriptions table.
The prescriptions table stores Ayurvedic prescription items for consultations.

Table Schema:
- id: UUID primary key
- consultation_id: Foreign key to consultations table
- patient_id: Foreign key to patients table
- doctor_id: Foreign key to doctors table
- name: Medicine/herbal name (mandatory)
- aushadha_kala: Medication timing (Abhakta, Pragbhakta, Madhyabhakta, Adhobhakta, Nishi)
- anupana: Vehicle/adjuvant (warm water, honey, ghee, Takra, milk, etc.)
- notes: Additional notes for this prescription item
- created_at: Timestamp when prescription was created
- updated_at: Timestamp when prescription was last updated
"""

from sqlalchemy import Column, String, Text, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
import uuid
from app.db.session import Base


class Prescription(Base):
    """Prescription model for storing individual Ayurvedic prescription items."""

    __tablename__ = "prescriptions"

    # Primary key - UUID
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)

    # Foreign keys
    consultation_id = Column(UUID(as_uuid=True), ForeignKey('consultations.id', ondelete='CASCADE'), nullable=False, index=True)
    patient_id = Column(UUID(as_uuid=True), ForeignKey('patients.id', ondelete='CASCADE'), nullable=False, index=True)
    doctor_id = Column(UUID(as_uuid=True), ForeignKey('doctors.id', ondelete='CASCADE'), nullable=False, index=True)

    # Prescription details
    name = Column(String(255), nullable=False)
    aushadha_kala = Column(String(50), nullable=True)  # Abhakta, Pragbhakta, Madhyabhakta, Adhobhakta, Nishi
    anupana = Column(String(100), nullable=True)       # warm water, honey, ghee, Takra, milk, etc.
    notes = Column(Text(), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    def __repr__(self):
        return f"<Prescription(id={self.id}, consultation_id={self.consultation_id}, name={self.name})>"

    def to_dict(self):
        """Convert prescription object to dictionary."""
        return {
            "id": str(self.id),
            "consultation_id": str(self.consultation_id),
            "patient_id": str(self.patient_id),
            "doctor_id": str(self.doctor_id),
            "name": self.name,
            "aushadha_kala": self.aushadha_kala,
            "anupana": self.anupana,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }
