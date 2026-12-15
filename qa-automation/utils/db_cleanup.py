from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import text

from test_data.personas import QA_PERSONAS
from utils.config import settings
from utils.db import get_session_factory


def _qa_persona_ids(session) -> dict[str, str]:
    ids: dict[str, str] = {}
    patient_email = QA_PERSONAS["patient"]["email"]
    doctor_email = QA_PERSONAS["doctor"]["email"]

    patient = session.execute(
        text(
            """
            SELECT p.id
            FROM patients p
            JOIN users u ON u.id = p.user_id
            WHERE u.email = :email
            LIMIT 1
            """
        ),
        {"email": patient_email},
    ).scalar()
    if patient is not None:
        ids["patient"] = str(patient)

    doctor = session.execute(
        text(
            """
            SELECT d.id
            FROM doctors d
            JOIN users u ON u.id = d.user_id
            WHERE u.email = :email
            LIMIT 1
            """
        ),
        {"email": doctor_email},
    ).scalar()
    if doctor is not None:
        ids["doctor"] = str(doctor)

    return ids


def _find_tagged_consultation_ids(
    session,
    *,
    run_id: Optional[str] = None,
    sweep: bool = False,
    older_than: Optional[datetime] = None,
    patient_id: Optional[str] = None,
    doctor_id: Optional[str] = None,
) -> list[str]:
    if not run_id and not sweep:
        return []

    clauses: list[str] = []
    params: dict[str, object] = {}

    if run_id:
        clauses.append(
            "(c.reason LIKE :reason_like OR c.description LIKE :desc_like OR c.intake_data::text LIKE :intake_like)"
        )
        params.update(
            {
                "reason_like": f"QA-{run_id}%",
                "desc_like": f"%run_id={run_id}%",
                "intake_like": f"%run_id={run_id}%",
            }
        )
    else:
        clauses.append(
            "(c.reason LIKE 'QA-%' OR c.description LIKE '%run_id=%' OR c.intake_data::text LIKE '%run_id=%')"
        )

    if older_than is not None:
        clauses.append("c.created_at < :cutoff")
        params["cutoff"] = older_than
    if patient_id:
        clauses.append("c.patient_id = CAST(:patient_id AS uuid)")
        params["patient_id"] = patient_id
    if doctor_id:
        clauses.append("c.doctor_id = CAST(:doctor_id AS uuid)")
        params["doctor_id"] = doctor_id

    sql = f"SELECT c.id FROM consultations c WHERE {' AND '.join(clauses)} ORDER BY c.created_at DESC"
    rows = session.execute(text(sql), params).scalars().all()
    return [str(row) for row in rows]


def _delete_rows(session, table: str, where: str, params: dict, dry_run: bool) -> int:
    if dry_run:
        row = session.execute(
            text(f"SELECT COUNT(*) FROM {table} WHERE {where}"), params
        ).scalar()
        return int(row or 0)
    result = session.execute(text(f"DELETE FROM {table} WHERE {where}"), params)
    return int(result.rowcount or 0)


def _delete_for_consultations(session, consultation_ids: list[str], dry_run: bool) -> dict[str, int]:
    counts = {
        "document_chunks": 0,
        "reports": 0,
        "prescription_documents": 0,
        "prescriptions": 0,
        "consultation_notes": 0,
        "appointments": 0,
        "consultations": 0,
    }

    for consultation_id in consultation_ids:
        cid = {"cid": consultation_id}
        report_ids = [
            str(row)
            for row in session.execute(
                text("SELECT id FROM reports WHERE consultation_id = CAST(:cid AS uuid)"), cid
            ).scalars().all()
        ]

        counts["document_chunks"] += _delete_rows(
            session,
            "document_chunks",
            "consultation_id = CAST(:cid AS uuid)",
            cid,
            dry_run,
        )
        for report_id in report_ids:
            counts["document_chunks"] += _delete_rows(
                session,
                "document_chunks",
                "document_id = CAST(:rid AS uuid) AND (consultation_id IS NULL OR consultation_id <> CAST(:cid AS uuid))",
                {"rid": report_id, "cid": consultation_id},
                dry_run,
            )

        for table in (
            "reports",
            "prescription_documents",
            "prescriptions",
            "consultation_notes",
            "appointments",
        ):
            counts[table] += _delete_rows(
                session,
                table,
                "consultation_id = CAST(:cid AS uuid)",
                cid,
                dry_run,
            )

        counts["consultations"] += _delete_rows(
            session,
            "consultations",
            "id = CAST(:cid AS uuid)",
            cid,
            dry_run,
        )

    return counts


def _with_session(session, callback):
    close_session = session is None
    if close_session:
        SessionLocal = get_session_factory()
        session = SessionLocal()
    try:
        return callback(session)
    finally:
        if close_session:
            session.close()


def cleanup_run_data(run_id: str, *, dry_run: bool = False, session=None) -> dict[str, int]:
    def _run(db_session):
        persona = _qa_persona_ids(db_session)
        patient_id = persona.get("patient")
        if not patient_id:
            return {"matched_consultations": 0, "skipped": "qa_patient_persona_not_found"}
        ids = _find_tagged_consultation_ids(
            db_session,
            run_id=run_id,
            patient_id=patient_id,
        )
        counts = _delete_for_consultations(db_session, ids, dry_run)
        counts["matched_consultations"] = len(ids)
        if not dry_run:
            db_session.commit()
        return counts

    return _with_session(session, _run)


def sweep_stale_qa_data(*, older_than_days: int = 7, dry_run: bool = False, session=None) -> dict[str, int]:
    cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)

    def _run(db_session):
        persona = _qa_persona_ids(db_session)
        patient_id = persona.get("patient")
        if not patient_id:
            return {"matched_consultations": 0, "skipped": "qa_patient_persona_not_found"}
        ids = _find_tagged_consultation_ids(
            db_session,
            sweep=True,
            older_than=cutoff,
            patient_id=patient_id,
        )
        counts = _delete_for_consultations(db_session, ids, dry_run)
        counts["matched_consultations"] = len(ids)
        if not dry_run:
            db_session.commit()
        return counts

    return _with_session(session, _run)


def main() -> int:
    parser = argparse.ArgumentParser(description="Cleanup tagged QA test data")
    parser.add_argument("--run-id", help="Delete data for one run id")
    parser.add_argument("--sweep", action="store_true", help="Delete stale tagged QA data")
    parser.add_argument(
        "--older-than-days",
        type=int,
        default=settings.cleanup_retention_days,
        help="Retention window for --sweep",
    )
    parser.add_argument("--dry-run", action="store_true", help="Count rows without deleting")
    args = parser.parse_args()

    try:
        if args.run_id:
            counts = cleanup_run_data(args.run_id, dry_run=args.dry_run)
        elif args.sweep:
            counts = sweep_stale_qa_data(older_than_days=args.older_than_days, dry_run=args.dry_run)
        else:
            parser.error("Provide --run-id or --sweep")
            return 2
    except Exception as exc:  # noqa: BLE001 - CLI should report and exit non-zero
        print(json.dumps({"error": str(exc)}))
        return 1

    print(json.dumps(counts, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
