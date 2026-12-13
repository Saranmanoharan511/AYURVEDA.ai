from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from utils.config import settings

_engine = None
_SessionLocal = None


def get_session_factory():
    global _engine, _SessionLocal
    if _SessionLocal is None:
        if not settings.database_url:
            raise RuntimeError("QA_DATABASE_URL is not configured")
        _engine = create_engine(settings.database_url, pool_pre_ping=True)
        _SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)
    return _SessionLocal


def get_consultation_by_reason(session, reason: str):
    return session.execute(
        text(
            """
            SELECT id, patient_id, doctor_id, reason, description, consultation_status
            FROM consultations
            WHERE reason = :reason
            ORDER BY created_at DESC
            LIMIT 1
            """
        ),
        {"reason": reason},
    ).mappings().first()


def get_appointment_by_reason(session, reason: str):
    return session.execute(
        text(
            """
            SELECT a.id, a.consultation_id, a.status, a.scheduled_date, a.session
            FROM appointments a
            JOIN consultations c ON c.id = a.consultation_id
            WHERE c.reason = :reason
            ORDER BY a.created_at DESC
            LIMIT 1
            """
        ),
        {"reason": reason},
    ).mappings().first()


def get_booked_slots_for_patient(session, patient_id: str, month_start: str, month_end: str):
    rows = session.execute(
        text(
            """
            SELECT a.scheduled_date, a.session
            FROM appointments a
            JOIN consultations c ON c.id = a.consultation_id
            WHERE c.patient_id = CAST(:patient_id AS uuid)
              AND a.scheduled_date >= CAST(:month_start AS date)
              AND a.scheduled_date <= CAST(:month_end AS date)
              AND a.status IN (
                  'WAITING_FOR_CONSULTATION',
                  'APPOINTMENT_BOOKED',
                  'WAITING_FOR_MEETING_SCHEDULE',
                  'MEETING_SCHEDULED'
              )
            """
        ),
        {"patient_id": patient_id, "month_start": month_start, "month_end": month_end},
    ).all()
    return {
        (row[0].isoformat() if hasattr(row[0], "isoformat") else str(row[0]), row[1])
        for row in rows
    }
