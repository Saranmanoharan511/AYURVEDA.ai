"""
Reset transactional data for fresh testing.

Keeps: users, patients, doctors (and patients.prakriti).
Wipes: consultations, appointments, consultation_notes, prescriptions,
prescription_documents, reports, patient_documents, document_chunks,
notifications, audit_logs.

S3 objects are intentionally left orphaned.

Usage:  python scripts/reset_data.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text
from app.db.session import database_engine

TABLES = [
    "consultation_notes",
    "appointments",
    "prescriptions",
    "prescription_documents",
    "reports",
    "patient_documents",
    "document_chunks",
    "notifications",
    "audit_logs",
    "consultations",
]


def main():
    truncate_sql = "TRUNCATE TABLE " + ", ".join(TABLES) + " RESTART IDENTITY CASCADE"
    with database_engine.begin() as conn:
        conn.execute(text(truncate_sql))
    print(f"Truncated {len(TABLES)} tables: {', '.join(TABLES)}")
    print("Kept: users, patients, doctors")


if __name__ == "__main__":
    main()
