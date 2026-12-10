"""
SQL Tool Service

Safe, read-only text-to-SQL queries for structured PostgreSQL data.
This tool allows the AI to query business data without destructive operations.

Architecture:
- Single LLM-generated SQL path (_execute_llm_generated_query):
  * natural-language question -> Bedrock text-to-SQL -> safety validation ->
    deterministic doctor/patient scope enforcement -> read-only transaction
    execution with statement_timeout and row cap
  * self-healing retry: a failed generation/execution is retried once with
    the database error fed back to the model
  * executed_sql is returned on SQLToolResponse so traces/callers always see
    the exact SQL that ran (no mutable instance state)
- Public helpers used by other services:
  * get_patient_by_client_id (orchestrator patient resolution, rag_tool)
"""

import time
import re
import uuid
import logging
import json
from decimal import Decimal
from typing import List, Dict, Any, Optional, Tuple

from sqlalchemy import text, select
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from datetime import datetime

from app.models.patient import Patient
from app.schemas.ai import SQLToolRequest, SQLToolResponse
from app.services.bedrock_service import BedrockService

# Configure logging
logger = logging.getLogger(__name__)

# Hard cap on rows returned by generated SQL
MAX_RESULT_ROWS = 200
SQL_STATEMENT_TIMEOUT_MS = 15000


class SQLTool:
    """
    SQL Tool for safe, read-only database queries.

    All natural-language questions are answered by LLM-generated SQL that is
    validated, scope-checked, and executed inside a READ ONLY transaction.
    """

    def __init__(self, db: Session):
        self.db = db
        self.bedrock_service = BedrockService()
        self.schema_info = self._get_schema_info()

    # ------------------------------------------------------------------
    # Schema documentation for text-to-SQL generation
    # ------------------------------------------------------------------

    def _get_schema_info(self) -> str:
        schema = """
DATABASE SCHEMA (PostgreSQL - use ONLY these real tables, they all exist):

patients (id UUID, client_id TEXT e.g. 'AYU-000001', user_id, full_name, date_of_birth, age, gender, phone, email, city, state, prakriti, created_at, updated_at)
doctors (id UUID, user_id, name, qualifications, specialization, status, created_at, updated_at)
consultations (id UUID, patient_id->patients.id, doctor_id->doctors.id, reason, description, consultation_status, started_at, completed_at, intake_data JSONB, created_at, updated_at)
  intake_data JSONB shape: {"vitals": {"height_cm","weight_kg","bp_systolic","bp_diastolic","pulse","temp_value","temp_unit","spo2","rbs","waist_cm","hip_cm"}, "prakriti": str, "vikriti": [str], "ashtavidha": {"nadi","mala","mutra","jihva","shabda","sparsha","drik","akriti"}, "assessment": {"agni","koshtha","ama","nadi_pariksha","dhatus":[str],"srotas":[str]}, "panchakarma_notes": str}
  Query JSONB fields with ->> e.g. c.intake_data->'vitals'->>'bp_systolic', c.intake_data->'assessment'->>'agni'. Check for NULL/empty intake_data before concluding no data.
  LAST-VISIT RULE: for "last/most recent visit" questions, filter out rows where the requested JSONB field is NULL or '' (e.g. AND c.intake_data->'vitals'->>'bp_systolic' IS NOT NULL AND c.intake_data->'vitals'->>'bp_systolic' <> ''), ORDER BY c.completed_at DESC NULLS LAST, c.created_at DESC, and treat the FIRST row as the answer - never mix values across different rows. If the question asks for THE last/most recent visit (singular), add LIMIT 1 so only that row is returned.
appointments (id UUID, consultation_id->consultations.id, scheduled_date DATE, scheduled_time TIME, timezone, session ('MORNING'/'AFTERNOON' in-clinic slot), zoom_meeting_url, status, created_at, updated_at)
consultation_notes (id UUID, consultation_id->consultations.id, doctor_id->doctors.id, diagnosis, ayurvedic_assessment, medicines, lifestyle_advice, diet_plan, follow_up_instructions, created_at, updated_at) - LEGACY: no UI writes to this table anymore; clinical findings now live in consultations.intake_data and prescriptions. Prefer intake_data for assessment/vitals questions.
prescriptions (id UUID, consultation_id->consultations.id, patient_id->patients.id, doctor_id->doctors.id, name, aushadha_kala, anupana, notes, created_at, updated_at)
patient_documents (id UUID, patient_id->patients.id, consultation_id->consultations.id, document_type, original_filename, content_type, file_size, upload_status, processing_status, uploaded_by, created_at, updated_at)
reports (id UUID, consultation_id->consultations.id, patient_id->patients.id, report_type, original_filename, content_type, file_size, upload_status, processing_status, uploaded_at)
  report_type values: medical_report, lab_results, treatment_plan, follow_up_note, other (doctor-attached, RAG-processed) plus 'intake_report' (auto-generated PDF of the intake form + prescriptions on every Save Intake) and 'prescription'. intake_report rows have processing_status='SKIPPED' by design - they are never sent to RAG, so do not treat SKIPPED as an error or missing data.
prescription_documents (id UUID, consultation_id->consultations.id, patient_id->patients.id, doctor_id->doctors.id, original_filename, content_type, file_size, generated_at)

IMPORTANT RULES:
- There are NO database views. Query the base tables above directly and JOIN them yourself.
- Patient public ID is patients.client_id (format 'AYU-000001'). Match with = or ILIKE.
- Patient name is patients.full_name - use ILIKE '%name%' for partial matching.
- Match user-provided names, cities and terms LITERALLY in ILIKE - do NOT correct or normalize spelling (stored data may use the user's exact spelling, e.g. 'Banglore' vs 'Bangalore').
- consultations.patient_id = patients.id ; consultations.doctor_id = doctors.id
- consultation_notes.consultation_id = consultations.id ; prescriptions.consultation_id = consultations.id
- appointments.consultation_id = consultations.id
- appointments has NO patient_id or doctor_id column - always reach patients/doctors THROUGH consultations (a.consultation_id = c.id, then filter c.patient_id / c.doctor_id). NEVER write a.patient_id or a.doctor_id.
- DOCTOR_ID context value is doctors.id (NOT users.id).
- consultation_status / appointment status values: APPOINTMENT_BOOKED, WAITING_FOR_MEETING_SCHEDULE, MEETING_SCHEDULED, WAITING_FOR_CONSULTATION, CONSULTATION_COMPLETED, WAITING_FOR_DOCTOR_REPORT, REPORT_UPLOADED, REPORT_SENT, CONSULTATION_CLOSED
- STATUS FILTERING - be precise about what the user asked:
  * "Scheduled/upcoming/active consultations" (no specific status named) -> consultation_status IN ('APPOINTMENT_BOOKED','WAITING_FOR_MEETING_SCHEDULE','MEETING_SCHEDULED','WAITING_FOR_CONSULTATION'). Do NOT add scheduled_date >= CURRENT_DATE unless the user explicitly asks for today/upcoming - stored dates may be past while the appointment is still scheduled.
  * A SPECIFIC status named by the user (e.g. "in appointment booked status", "meeting scheduled", "completed") -> filter that EXACT value only: consultation_status = 'APPOINTMENT_BOOKED'. Never expand a named status into a range.
  * "Waiting" (as in the dashboard's Waiting bucket) -> consultation_status IN ('APPOINTMENT_BOOKED','WAITING_FOR_MEETING_SCHEDULE').
  * appointments.status mirrors consultations.consultation_status - filter whichever table the question is about.
- "Today" means the clinic's local date (Asia/Kolkata), not UTC.
- Output ONLY a valid PostgreSQL SELECT query ending with LIMIT 100. No explanations, no markdown.
- "Documents/files/reports attached to a patient" can live in BOTH patient_documents AND reports - always UNION ALL both tables so nothing is missed.
- COUNTING RULE: for "how many X" questions use COUNT(*) or COUNT(DISTINCT col) WITHOUT GROUP BY. For comparing counts across categories (e.g. MORNING vs AFTERNOON sessions, per-status totals) use ONE row with COUNT(CASE WHEN <cond> THEN 1 END) AS <alias> per category - do NOT use UNION ALL, which returns rows with mismatched column names. Only add GROUP BY when the user explicitly asks for a per-group/per-patient breakdown (e.g. "consultations per patient"). COUNT(*) ... GROUP BY client_id returns one row per group - the count is per-group, NOT the total.

JOIN PATTERNS:
- Patient + consultations: SELECT p.client_id, p.full_name, c.reason, c.consultation_status, c.created_at FROM consultations c JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001'
- Consultation + doctor: ... JOIN doctors d ON c.doctor_id = d.id
- Consultation + notes: JOIN consultation_notes n ON n.consultation_id = c.id
- Consultation + prescriptions: JOIN prescriptions pr ON pr.consultation_id = c.id
- Patient + documents: SELECT p.client_id, pd.document_type, pd.original_filename, pd.processing_status FROM patient_documents pd JOIN patients p ON pd.patient_id = p.id WHERE p.client_id = 'AYU-000001'
- Patient + reports: SELECT p.client_id, r.report_type, r.original_filename FROM reports r JOIN patients p ON r.patient_id = p.id WHERE p.client_id = 'AYU-000001'

EXAMPLES:
- "How many patients do I have?" -> SELECT COUNT(*) AS total_patients FROM patients;
- "Which patient complained of knee pain and when is the appointment?" -> SELECT p.client_id, p.full_name, c.reason, a.scheduled_date, a.scheduled_time FROM consultations c JOIN patients p ON c.patient_id = p.id LEFT JOIN appointments a ON a.consultation_id = c.id WHERE (c.reason ILIKE '%knee pain%' OR c.description ILIKE '%knee pain%') ORDER BY a.scheduled_date DESC LIMIT 100;  -- symptom searches go in c.reason / c.description, NEVER in intake_data assessment fields.
- "Show me consultations for AYU-000001" -> SELECT c.id, c.reason, c.description, c.consultation_status, c.created_at FROM consultations c JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001' ORDER BY c.created_at DESC LIMIT 100;
- "What prescriptions were given to patient Saran M?" -> SELECT pr.name, pr.aushadha_kala, pr.anupana, pr.notes FROM prescriptions pr JOIN patients p ON pr.patient_id = p.id WHERE p.full_name ILIKE '%Saran M%' LIMIT 100;
- "Show me all documents for patient AYU-000001" -> SELECT 'patient_document' AS source, pd.document_type AS type, pd.original_filename, pd.upload_status, pd.processing_status FROM patient_documents pd JOIN patients p ON pd.patient_id = p.id WHERE p.client_id = 'AYU-000001' UNION ALL SELECT 'report' AS source, r.report_type AS type, r.original_filename, r.upload_status, r.processing_status FROM reports r JOIN patients p ON r.patient_id = p.id WHERE p.client_id = 'AYU-000001' LIMIT 100;
- "What was the diagnosis for AYU-000001?" -> SELECT n.diagnosis, n.ayurvedic_assessment, n.medicines, n.lifestyle_advice, n.diet_plan, n.follow_up_instructions, n.created_at FROM consultation_notes n JOIN consultations c ON n.consultation_id = c.id JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001' ORDER BY n.created_at DESC LIMIT 100;
- "What was the BP / pulse / agni at the last visit for AYU-000001?" -> SELECT c.consultation_status, c.completed_at, c.intake_data->'vitals'->>'bp_systolic' AS bp_sys, c.intake_data->'vitals'->>'bp_diastolic' AS bp_dia, c.intake_data->'vitals'->>'pulse' AS pulse, c.intake_data->'assessment'->>'agni' AS agni FROM consultations c JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001' AND c.intake_data->'vitals'->>'bp_systolic' IS NOT NULL AND c.intake_data->'vitals'->>'bp_systolic' <> '' ORDER BY c.completed_at DESC NULLS LAST, c.created_at DESC LIMIT 1;  -- singular "last visit" question: LIMIT 1 returns only the latest visit that recorded vitals; do NOT return vitals from older visits as if they were the latest.
- "Show intake reports for AYU-000001" -> SELECT r.report_type, r.original_filename, r.uploaded_at FROM reports r JOIN patients p ON r.patient_id = p.id WHERE p.client_id = 'AYU-000001' AND r.report_type = 'intake_report' ORDER BY r.uploaded_at DESC LIMIT 100;
- "How many appointments are scheduled today?" -> SELECT COUNT(*) AS scheduled_today FROM appointments a JOIN consultations c ON a.consultation_id = c.id WHERE a.scheduled_date = CURRENT_DATE AND c.doctor_id = '<DOCTOR_ID>';
- "How many patients do I have?" -> SELECT COUNT(*) AS total_patients FROM patients;  -- NEVER add GROUP BY p.client_id to a count question unless the user asks for a per-patient breakdown; COUNT(*) with GROUP BY returns one count PER GROUP, not the total.
- "What panchakarma procedures were recommended for AYU-000001?" -> SELECT c.intake_data->>'panchakarma_notes' AS panchakarma_notes FROM consultations c JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001' AND c.intake_data->>'panchakarma_notes' IS NOT NULL AND c.intake_data->>'panchakarma_notes' <> '' ORDER BY c.created_at DESC LIMIT 100;  -- panchakarma_notes is a top-level intake_data TEXT field, NOT a prescriptions row.
- "What was the nadi pariksha / agni / koshtha for AYU-000001?" -> SELECT c.consultation_status, c.created_at, c.intake_data->'assessment'->>'nadi_pariksha' AS nadi_pariksha, c.intake_data->'assessment'->>'agni' AS agni, c.intake_data->'assessment'->>'koshtha' AS koshtha, c.intake_data->'assessment'->>'ama' AS ama FROM consultations c JOIN patients p ON c.patient_id = p.id WHERE p.client_id = 'AYU-000001' AND c.intake_data IS NOT NULL ORDER BY c.created_at DESC LIMIT 100;
"""
        return schema

    # ------------------------------------------------------------------
    # Public entry point - single text-to-SQL pipeline
    # ------------------------------------------------------------------

    def execute_query(self, request: SQLToolRequest) -> SQLToolResponse:
        start_time = time.time()

        user_query = (request.filters or {}).get('user_query', '')

        logger.info(f"[SQL TOOL] === EXECUTE QUERY START ===")
        logger.info(f"[SQL TOOL] User Query: {user_query}")
        logger.info(f"[SQL TOOL] Patient ID: {request.patient_id}")
        logger.info(f"[SQL TOOL] Doctor ID: {request.doctor_id}")

        try:
            results, executed_sql = self._execute_llm_generated_query(request, user_query)

            execution_time = (time.time() - start_time) * 1000

            logger.info(f"[SQL TOOL] === EXECUTE QUERY COMPLETE ===")
            logger.info(f"[SQL TOOL] Row Count: {len(results)}")
            logger.info(f"[SQL TOOL] Execution Time: {execution_time:.2f}ms")
            logger.info(f"[SQL TOOL] Executed SQL: {executed_sql}")
            logger.info(f"[SQL TOOL] Results: {json.dumps(results, indent=2, default=str)}")

            return SQLToolResponse(
                results=results,
                row_count=len(results),
                execution_time_ms=execution_time,
                executed_sql=executed_sql
            )

        except Exception:
            execution_time = (time.time() - start_time) * 1000
            logger.error(f"[SQL TOOL] EXECUTE QUERY FAILED after {execution_time:.2f}ms")
            raise

    # ------------------------------------------------------------------
    # Serialization helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _serialize_value(value: Any) -> Any:
        """Convert DB-native types to JSON-safe Python types, preserving
        native Python types (int, float, bool) instead of coercing to str."""
        if value is None:
            return None
        if isinstance(value, uuid.UUID):
            return str(value)
        if isinstance(value, Decimal):
            return float(value)
        if isinstance(value, (datetime,)):
            return value.isoformat()
        if hasattr(value, "isoformat"):
            # date, time, timedelta etc.
            try:
                return value.isoformat()
            except Exception:
                return str(value)
        return value

    # ------------------------------------------------------------------
    # Public helper queries (used by orchestrator / rag_tool)
    # ------------------------------------------------------------------

    def get_patient_by_client_id(self, client_id: str) -> Optional[Dict[str, Any]]:
        query = select(Patient).where(Patient.client_id == client_id)
        result = self.db.execute(query).scalar_one_or_none()
        if not result:
            return None
        return {
            "patient_id": str(result.id),
            "client_id": result.client_id,
            "full_name": result.full_name,
            "email": result.email,
            "phone": result.phone,
            "date_of_birth": self._serialize_value(result.date_of_birth),
            "gender": result.gender,
            "city": result.city,
            "state": result.state
        }

    def find_patient_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """
        Resolve a patient by (partial) full name. Returns the patient dict
        only when exactly one patient matches - ambiguous names return None
        so the caller falls back to unscoped behavior rather than guessing.
        """
        if not name or not name.strip():
            return None
        query = select(Patient).where(Patient.full_name.ilike(f"%{name.strip()}%"))
        results = self.db.execute(query).scalars().all()
        if len(results) != 1:
            return None
        result = results[0]
        return {
            "patient_id": str(result.id),
            "client_id": result.client_id,
            "full_name": result.full_name,
            "email": result.email,
            "phone": result.phone,
            "date_of_birth": self._serialize_value(result.date_of_birth),
            "gender": result.gender,
            "city": result.city,
            "state": result.state
        }

    # ------------------------------------------------------------------
    # LLM-generated SQL path
    # ------------------------------------------------------------------

    def _execute_llm_generated_query(
        self, request: SQLToolRequest, user_query: str
    ) -> Tuple[List[Dict[str, Any]], str]:
        logger.info(f"[SQL TOOL] === LLM GENERATED QUERY START ===")
        logger.info(f"[SQL TOOL] User Query: {user_query}")

        if not user_query:
            raise ValueError("User query is required for SQL generation")

        max_attempts = 2  # initial generation + one self-healing retry
        last_error: Optional[BaseException] = None

        for attempt in range(1, max_attempts + 1):
            error_feedback = str(last_error)[:500] if last_error else None
            generated_sql = self._generate_sql_with_llm(user_query, request, error_feedback)

            logger.info(f"[SQL TOOL] Generated SQL (attempt {attempt}): {generated_sql}")

            if not self._validate_sql_safety(generated_sql):
                last_error = ValueError("Generated SQL failed safety validation")
                logger.error(f"[SQL TOOL] SQL SAFETY VALIDATION FAILED (attempt {attempt})")
                continue

            scope_error = self._enforce_authorization_scope(generated_sql, request, user_query)
            if scope_error:
                last_error = ValueError(scope_error)
                logger.warning(f"[SQL TOOL] AUTHORIZATION SCOPE CHECK FAILED (attempt {attempt}): {scope_error}")
                continue

            try:
                results, executed_sql = self._execute_safe_sql(generated_sql)
                logger.info(f"[SQL TOOL] === LLM GENERATED QUERY COMPLETE (attempt {attempt}) ===")
                return results, executed_sql
            except Exception as e:
                last_error = e
                logger.warning(f"[SQL TOOL] SQL execution failed (attempt {attempt}): {e}")

        raise RuntimeError(
            f"SQL generation/execution failed after {max_attempts} attempts: {last_error}"
        ) from last_error

    def _generate_sql_with_llm(
        self, user_query: str, request: SQLToolRequest, error_feedback: Optional[str] = None
    ) -> str:
        logger.info(f"[SQL TOOL] === LLM SQL GENERATION START ===")
        logger.info(f"[SQL TOOL] User Query: {user_query}")

        if not self.bedrock_service.is_available():
            logger.error(f"[SQL TOOL] Bedrock service not available")
            raise RuntimeError("Bedrock service is not available for SQL generation")

        # Deterministic scoping rules - the LLM is TOLD the scope, and
        # _enforce_authorization_scope verifies the generated SQL honors it.
        doctor_scope = (
            f"'{request.doctor_id}' - you MUST restrict results to this doctor's data "
            "(e.g. WHERE c.doctor_id = '<DOCTOR_ID>' or pr.doctor_id = '<DOCTOR_ID>')"
            if request.doctor_id else
            "Not specified - do NOT restrict results to a specific doctor"
        )
        patient_scope = (
            f"patients.id = '{request.patient_id}' - you MUST restrict results to this patient"
            if request.patient_id else
            "Not specified"
        )

        context = f"""
You are an expert Text-to-SQL assistant for an Ayurveda clinical database.
Convert the natural language question into a safe, accurate PostgreSQL SELECT query using the real tables below.

{self.schema_info}

USER QUESTION: {user_query}

SCOPE (mandatory):
- Doctor ID (doctors.id): {doctor_scope}
- Patient ID (patients.id): {patient_scope}
{('PREVIOUS ATTEMPT FAILED - fix the SQL accordingly: ' + error_feedback) if error_feedback else ''}

Generate the SQL query:
"""

        from app.schemas.ai import BedrockRequest

        bedrock_request = BedrockRequest(
            prompt=context,
            model_id=self.bedrock_service.model_id,
            max_tokens=1500,
            temperature=0.1,
            system_prompt="You are a SQL expert. Generate only SQL queries, no explanations."
        )

        try:
            logger.info(f"[SQL TOOL] Invoking Bedrock for SQL generation")
            response = self.bedrock_service.invoke_model(bedrock_request)
            sql_query = response.text.strip()
            sql_query = re.sub(r'```sql\s*', '', sql_query)
            sql_query = re.sub(r'```\s*', '', sql_query)
            sql_query = sql_query.strip()

            logger.info(f"[SQL TOOL] Raw Bedrock Response: {response.text}")
            logger.info(f"[SQL TOOL] Cleaned SQL Query: {sql_query}")

            if not sql_query.lower().startswith('select'):
                logger.error(f"[SQL TOOL] LLM did not generate a SELECT query")
                raise ValueError("LLM did not generate a SELECT query")

            logger.info(f"[SQL TOOL] === LLM SQL GENERATION COMPLETE ===")
            return sql_query

        except Exception as e:
            logger.error(f"[SQL TOOL] LLM SQL GENERATION FAILED: {str(e)}")
            raise RuntimeError(f"Failed to generate SQL with LLM: {e}") from e

    # ------------------------------------------------------------------
    # Safety layers
    # ------------------------------------------------------------------

    def _validate_sql_safety(self, sql_query: str) -> bool:
        logger.info(f"[SQL TOOL] === SQL SAFETY VALIDATION START ===")
        logger.info(f"[SQL TOOL] Validating SQL: {sql_query}")

        sql_lower = sql_query.lower()

        # Use word-boundary matching to avoid false positives in column names
        # This prevents matching "script" inside "description" or other column names
        dangerous_keywords = [
            r'\bdrop\b', r'\bdelete\b', r'\btruncate\b', r'\binsert\b', r'\bupdate\b',
            r'\balter\b', r'\bcreate\b', r'\bgrant\b', r'\brevoke\b', r'\bexec\b',
            r'\bexecute\b', r'\bscript\b', r'\bjavascript\b', r'--', r'/\*', r'\*/',
            # Additional write/escape vectors
            r'\binto\b', r'\bcopy\b', r'\bmerge\b', r'\bcall\b', r'\bdo\b',
            r'\bfor\s+update\b', r'\block\b', r'\bvacuum\b', r'\banalyze\b',
            # Dangerous functions / catalog access / session control
            r'pg_sleep', r'pg_read_file', r'pg_ls_dir', r'pg_stat_file',
            r'pg_terminate', r'pg_cancel', r'set_config', r'lo_import', r'lo_export',
            r'dblink', r'\bset\b', r'\breset\b',
            r'information_schema', r'pg_catalog', r'pg_tables', r'pg_roles',
            # Sensitive tables/columns that must never be exposed to the LLM
            r'\busers\b', r'cognito_sub', r'\bpassword\b', r'\bsecret\b',
            r'\btoken\b', r'\bapi_key\b'
        ]

        for keyword in dangerous_keywords:
            if re.search(keyword, sql_lower):
                logger.warning(f"[SQL TOOL] Dangerous keyword detected: {keyword}")
                return False

        # Must be a pure read-only SELECT. Anything else (WITH ... , INSERT,
        # UPDATE, VALUES, etc.) is rejected - CTEs can smuggle writes.
        stripped_lower = sql_query.strip().lower()
        if not stripped_lower.startswith('select'):
            logger.warning(f"[SQL TOOL] Query does not start with SELECT")
            return False
        if stripped_lower.startswith('with') or re.match(r'^\s*with\b', sql_lower):
            logger.warning(f"[SQL TOOL] CTE (WITH) queries are not allowed")
            return False

        # Reject queries containing a semicolon anywhere except a single
        # optional trailing terminator (prevents stacked statements)
        stripped = sql_query.strip().rstrip(';')
        if ';' in stripped:
            logger.warning(f"[SQL TOOL] Multiple statements detected")
            return False

        logger.info(f"[SQL TOOL] SQL SAFETY VALIDATION PASSED")
        return True

    def _enforce_authorization_scope(
        self, sql_query: str, request: SQLToolRequest, user_query: str
    ) -> Optional[str]:
        """
        Deterministic authorization check for LLM-generated SQL.

        When a doctor_id or patient_id scope is provided, the generated SQL
        MUST reference that scope - otherwise it could silently return
        cross-doctor / cross-patient data. Returns an error string when the
        scope is missing, None when the query is properly scoped.

        Accepted patient references: the patients.id UUID OR the public
        client_id (AYU-XXXXXX) found in the user's question.
        """
        sql_lower = sql_query.lower()

        if request.doctor_id:
            doctor_uuid = str(request.doctor_id).lower()
            if doctor_uuid not in sql_lower:
                return (
                    "Generated SQL is not scoped to the requesting doctor. "
                    f"It must filter consultations by doctor_id = '{request.doctor_id}'."
                )

        if request.patient_id:
            patient_uuid = str(request.patient_id).lower()
            client_ids = [c.lower() for c in re.findall(r'AYU-\d+', user_query, re.IGNORECASE)]
            scoped = patient_uuid in sql_lower or any(c in sql_lower for c in client_ids)
            if not scoped:
                return (
                    "Generated SQL is not scoped to the requested patient. "
                    f"It must filter by patient_id = '{request.patient_id}' "
                    "or the patient's client_id (AYU-XXXXXX)."
                )

        return None

    def _enforce_row_limit(self, sql_query: str, max_rows: int = MAX_RESULT_ROWS) -> str:
        """
        Ensure the query cannot return unbounded result sets.
        Appends LIMIT if the query does not already contain one.
        """
        stripped = sql_query.strip().rstrip(';')
        if re.search(r'\blimit\b', stripped, re.IGNORECASE):
            return stripped + ';'
        return f"{stripped} LIMIT {max_rows};"

    def _execute_safe_sql(self, sql_query: str) -> Tuple[List[Dict[str, Any]], str]:
        logger.info(f"[SQL TOOL] === SAFE SQL EXECUTION START ===")
        logger.info(f"[SQL TOOL] Executing SQL: {sql_query}")

        # Enforce a hard row cap so the LLM can never pull unbounded data
        safe_sql = self._enforce_row_limit(sql_query)

        try:
            # Execute on a dedicated connection inside an explicit READ ONLY
            # transaction - defense in depth alongside _validate_sql_safety.
            # Using a separate connection keeps the session's transaction
            # state untouched (it may already hold prior reads).
            bind = self.db.get_bind()
            with bind.connect() as conn:
                with conn.begin():
                    conn.execute(text("SET TRANSACTION READ ONLY"))
                    conn.execute(
                        text(f"SET LOCAL statement_timeout = '{SQL_STATEMENT_TIMEOUT_MS}'")
                    )
                    result = conn.execute(text(safe_sql))
                    rows = result.fetchall()
                    column_names = list(result.keys())

            logger.info(f"[SQL TOOL] Database returned {len(rows)} rows")

            if rows:
                results = [
                    {
                        column_names[i]: self._serialize_value(row[i])
                        for i in range(len(column_names))
                    }
                    for row in rows
                ]
            else:
                results = []
                logger.warning(f"[SQL TOOL] Database returned 0 rows - empty result set")

            logger.info(f"[SQL TOOL] Database Results: {json.dumps(results, indent=2, default=str)}")
            logger.info(f"[SQL TOOL] === SAFE SQL EXECUTION COMPLETE ===")

            return results, safe_sql
        except SQLAlchemyError:
            logger.error(f"[SQL TOOL] SQL EXECUTION FAILED", exc_info=True)
            raise
        except Exception:
            logger.error(f"[SQL TOOL] UNEXPECTED ERROR DURING SQL EXECUTION", exc_info=True)
            raise
