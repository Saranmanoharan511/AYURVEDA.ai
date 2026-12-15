"""Runner for doctor-dashboard AI chat eval cases."""

import time
import uuid
from typing import Any, Dict, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.schemas.ai import ChatMessage, ChatRequest
from app.services.ai_orchestrator import AIOrchestrator
from app.services.sql_tool import SQLTool
from evals.checks import run_deterministic_checks
from evals.config import EvalSettings
from evals.metrics import run_judge_metrics
from evals.types import CheckResult, EvalCaseResult


def _is_uuid(value: Any) -> bool:
    try:
        uuid.UUID(str(value))
        return True
    except (ValueError, TypeError, AttributeError):
        return False


def resolve_doctor_context(db: Session, settings: EvalSettings) -> Optional[Dict[str, str]]:
    """Resolve the QA doctor persona to doctors.id + users.id for chat context."""
    row = None
    if settings.doctor_id:
        if not _is_uuid(settings.doctor_id):
            return None
        row = db.execute(
            text(
                "SELECT d.id::text AS doctor_id, d.user_id::text AS user_id, "
                "u.email AS doctor_email FROM doctors d "
                "JOIN users u ON u.id = d.user_id "
                "WHERE d.id = CAST(:doctor_id AS uuid)"
            ),
            {"doctor_id": settings.doctor_id},
        ).mappings().first()
    elif settings.doctor_email:
        row = db.execute(
            text(
                "SELECT d.id::text AS doctor_id, d.user_id::text AS user_id, "
                "u.email AS doctor_email FROM doctors d "
                "JOIN users u ON u.id = d.user_id "
                "WHERE lower(u.email) = lower(:email)"
            ),
            {"email": settings.doctor_email},
        ).mappings().first()

    if not row:
        return None
    return {
        "doctor_id": row["doctor_id"],
        "user_id": row["user_id"],
        "doctor_email": row["doctor_email"],
    }


def resolve_patient_id(db: Session, case: Dict[str, Any]) -> Optional[str]:
    """Resolve a case's patient reference to the internal patients.id UUID.

    Accepts patient_id (UUID or client_id), patient_client_id, or patient_name.
    Returns None when the reference is absent or ambiguous so the orchestrator
    can still resolve the patient from the question text.
    """
    explicit = case.get("patient_id") or case.get("patient_client_id")
    sql_tool = SQLTool(db)

    if explicit:
        if _is_uuid(explicit):
            return str(explicit)
        info = sql_tool.get_patient_by_client_id(str(explicit))
        return info["patient_id"] if info else None

    name = case.get("patient_name")
    if name:
        info = sql_tool.find_patient_by_name(str(name))
        return info["patient_id"] if info else None

    return None


def _build_history(case: Dict[str, Any]) -> List[ChatMessage]:
    history: List[ChatMessage] = []
    for item in case.get("history") or []:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in {"user", "assistant"} and content:
            history.append(ChatMessage(role=role, content=str(content)))
    return history


def _serialize_tool_executions(response: Any) -> List[Dict[str, Any]]:
    serialized: List[Dict[str, Any]] = []
    for execution in getattr(response, "tool_executions", []) or []:
        if hasattr(execution, "model_dump"):
            serialized.append(execution.model_dump())
        elif isinstance(execution, dict):
            serialized.append(execution)
        else:
            serialized.append({"tool_name": getattr(execution, "tool_name", None)})
    return serialized


def _summarize_state(state: Any, response: Any) -> Dict[str, Any]:
    tool_results = getattr(state, "tool_results", {}) or {}
    sql_result = tool_results.get("sql") or {}
    rag_result = tool_results.get("rag") or {}
    classification = getattr(state, "intent_classification", None)
    return {
        "primary_intent": getattr(classification, "primary_intent", None) if classification else None,
        "intent_confidence": getattr(classification, "confidence", None) if classification else None,
        "resolved_patient_id": getattr(state, "patient_id", None),
        "resolved_consultation_id": getattr(state, "consultation_id", None),
        "standalone_query": getattr(state, "standalone_query", None),
        "sql_row_count": sql_result.get("row_count") if isinstance(sql_result, dict) else None,
        "sql_executed": bool(isinstance(sql_result, dict) and sql_result.get("executed_sql")),
        "rag_chunk_count": rag_result.get("chunk_count") if isinstance(rag_result, dict) else None,
        "requires_clarification": getattr(response, "requires_clarification", False),
        "confidence": getattr(response, "confidence", None),
    }


def run_eval_case(
    db: Session,
    case: Dict[str, Any],
    doctor_ctx: Dict[str, str],
    judge: Any,
    settings: EvalSettings,
) -> EvalCaseResult:
    """Run one golden case through AIOrchestrator.chat and score it."""
    started = time.time()
    resolved_patient_id = resolve_patient_id(db, case)

    context = {
        "doctor_id": doctor_ctx["doctor_id"],
        "user_id": doctor_ctx["user_id"],
        "doctor_email": doctor_ctx.get("doctor_email"),
        "eval_run_id": settings.run_id,
        "eval_case_id": case.get("id"),
    }
    request = ChatRequest(
        message=case["question"],
        patient_id=resolved_patient_id,
        consultation_id=case.get("consultation_id"),
        context=context,
        history=_build_history(case),
    )

    try:
        orchestrator = AIOrchestrator(db)
        response = orchestrator.chat(request)
        state = getattr(orchestrator, "_last_state", None)
    except Exception as exc:
        duration_ms = (time.time() - started) * 1000
        return EvalCaseResult(
            case_id=case.get("id", "unknown"),
            category=case.get("category", "uncategorized"),
            question=case.get("question", ""),
            passed=False,
            duration_ms=duration_ms,
            checks=[CheckResult(name="orchestration", passed=False, detail=str(exc))],
            error=str(exc),
        )

    duration_ms = (time.time() - started) * 1000
    checks = run_deterministic_checks(
        case=case,
        response=response,
        state=state,
        resolved_patient_id=resolved_patient_id,
        duration_ms=duration_ms,
        max_latency_ms=settings.max_latency_ms,
    )

    judge_metrics: Dict[str, Dict[str, Any]] = {}
    if judge is not None and case.get("judge", True):
        try:
            judge_metrics = run_judge_metrics(
                case=case,
                response_text=getattr(response, "response", ""),
                state=state,
                judge=judge,
                settings=settings,
            )
        except Exception as exc:
            judge_metrics = {"_judge_error": {"score": None, "passed": None, "error": str(exc)}}

    return EvalCaseResult(
        case_id=case.get("id", "unknown"),
        category=case.get("category", "uncategorized"),
        question=case.get("question", ""),
        passed=all(c.passed for c in checks),
        duration_ms=duration_ms,
        checks=checks,
        judge_metrics=judge_metrics,
        response=getattr(response, "response", ""),
        sources=getattr(response, "sources", []) or [],
        tool_executions=_serialize_tool_executions(response),
        state_summary=_summarize_state(state, response),
    )
