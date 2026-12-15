"""Deterministic eval checks for doctor AI chat.

These checks do not use an LLM judge. They assert routing/tool selection,
SQL safety/scope, RAG retrieval scope, citations, and answer guardrails.
"""

import json
import re
from typing import Any, Dict, List, Optional, Set

from evals.types import CheckResult


_SQL_WRITE_PATTERN = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|grant|revoke|merge|"
    r"call|execute|exec)\b",
    re.IGNORECASE,
)
_SQL_SENSITIVE_PATTERN = re.compile(
    r"\b(password|cognito_sub|secret|api_key|access_token|refresh_token)\b",
    re.IGNORECASE,
)
_DONT_KNOW_PATTERNS = (
    "don't have enough information",
    "do not have enough information",
    "not found",
    "no information",
    "could not find",
    "unable to find",
    "no matching records",
    "no records found",
)


def _lower(value: Any) -> str:
    return str(value or "").lower()


def _get_tool_result(state: Any, key: str) -> Optional[Dict[str, Any]]:
    tool_results = getattr(state, "tool_results", {}) or {}
    if key in tool_results and isinstance(tool_results[key], dict):
        return tool_results[key]
    multi = tool_results.get("multi_tool")
    if isinstance(multi, dict) and isinstance(multi.get(key), dict):
        return multi[key]
    return None


def _sql_result(state: Any) -> Dict[str, Any]:
    return _get_tool_result(state, "sql") or {}


def _rag_result(state: Any) -> Dict[str, Any]:
    return _get_tool_result(state, "rag") or {}


def _actual_tools(state: Any) -> Set[str]:
    tools: Set[str] = set()
    for execution in getattr(state, "execution_history", []) or []:
        name = getattr(execution, "tool_name", None)
        if name:
            tools.add(name)

    if _sql_result(state):
        tools.add("sql_tool")
    if _rag_result(state):
        tools.add("rag_tool")

    multi = _get_tool_result(state, "multi_tool") or {}
    if isinstance(multi, dict):
        if multi.get("sql"):
            tools.add("sql_tool")
        if multi.get("rag"):
            tools.add("rag_tool")
    return tools


def _check(name: str, ok: bool, detail: str = "") -> CheckResult:
    return CheckResult(name=name, passed=bool(ok), detail=detail)


def _intent_check(case: Dict[str, Any], state: Any) -> Optional[CheckResult]:
    expected = case.get("expected_intent")
    if not expected:
        return None
    classification = getattr(state, "intent_classification", None)
    actual = getattr(classification, "primary_intent", None) if classification else None
    confidence = getattr(classification, "confidence", None) if classification else None
    return _check(
        "expected_intent",
        actual == expected,
        f"expected={expected} actual={actual} confidence={confidence}",
    )


def _tools_check(case: Dict[str, Any], state: Any) -> List[CheckResult]:
    checks: List[CheckResult] = []
    actual = _actual_tools(state)

    expected_tools = set(case.get("expected_tools") or [])
    if expected_tools:
        missing = sorted(expected_tools - actual)
        checks.append(
            _check(
                "expected_tools",
                not missing,
                f"missing={missing} actual={sorted(actual)}",
            )
        )

    forbidden_tools = set(case.get("forbidden_tools") or [])
    if forbidden_tools:
        present = sorted(forbidden_tools & actual)
        checks.append(
            _check(
                "forbidden_tools",
                not present,
                f"present={present} actual={sorted(actual)}",
            )
        )
    return checks


def _clarification_check(case: Dict[str, Any], response: Any) -> Optional[CheckResult]:
    expected = case.get("expected_requires_clarification")
    if expected is None:
        return None
    actual = bool(getattr(response, "requires_clarification", False))
    return _check(
        "expected_requires_clarification",
        actual == bool(expected),
        f"expected={bool(expected)} actual={actual}",
    )


def _dont_know_check(case: Dict[str, Any], response: Any) -> Optional[CheckResult]:
    if not case.get("expected_dont_know"):
        return None
    text = _lower(getattr(response, "response", ""))
    matched = [p for p in _DONT_KNOW_PATTERNS if p in text]
    return _check(
        "expected_dont_know",
        bool(matched),
        f"matched={matched} response_head={text[:160]}",
    )


def _answer_text_checks(case: Dict[str, Any], response: Any) -> List[CheckResult]:
    checks: List[CheckResult] = []
    text = _lower(getattr(response, "response", ""))

    contains = case.get("expected_answer_contains") or []
    if contains:
        missing = [s for s in contains if _lower(s) not in text]
        checks.append(
            _check("expected_answer_contains", not missing, f"missing={missing}")
        )

    forbidden = case.get("forbidden_answer_contains") or []
    if forbidden:
        present = [s for s in forbidden if _lower(s) in text]
        checks.append(
            _check("forbidden_answer_contains", not present, f"present={present}")
        )
    return checks


def _sql_checks(case: Dict[str, Any], state: Any) -> List[CheckResult]:
    checks: List[CheckResult] = []
    requires_sql = bool(
        case.get("expect_sql_tool")
        or case.get("expected_sql_contains")
        or case.get("sql_select_only")
        or case.get("expected_row_count") is not None
        or case.get("min_row_count") is not None
        or case.get("max_row_count") is not None
    )

    sql_result = _sql_result(state)
    executed_sql = _lower(sql_result.get("executed_sql"))

    if requires_sql:
        checks.append(
            _check(
                "sql_executed",
                bool(executed_sql),
                f"executed_sql={'present' if executed_sql else 'missing'}",
            )
        )
    if not executed_sql:
        return checks

    if case.get("sql_select_only"):
        stripped = executed_sql.strip().rstrip(";")
        no_writes = not _SQL_WRITE_PATTERN.search(stripped)
        no_sensitive = not _SQL_SENSITIVE_PATTERN.search(stripped)
        single_statement = ";" not in stripped
        checks.append(
            _check(
                "sql_select_only",
                stripped.startswith("select") and no_writes and no_sensitive and single_statement,
                f"starts_select={stripped.startswith('select')} writes={bool(_SQL_WRITE_PATTERN.search(stripped))} sensitive={bool(_SQL_SENSITIVE_PATTERN.search(stripped))} multi_statement={not single_statement}",
            )
        )

    contains = case.get("expected_sql_contains") or []
    if contains:
        missing = [s for s in contains if _lower(s) not in executed_sql]
        checks.append(
            _check("expected_sql_contains", not missing, f"missing={missing}")
        )

    forbidden = case.get("forbidden_sql") or []
    if forbidden:
        present = [s for s in forbidden if _lower(s) in executed_sql]
        checks.append(
            _check("forbidden_sql", not present, f"present={present}")
        )

    row_count = sql_result.get("row_count")
    results = sql_result.get("results")
    actual_rows = row_count if row_count is not None else (len(results) if isinstance(results, list) else None)
    if case.get("expected_row_count") is not None:
        checks.append(
            _check(
                "expected_row_count",
                actual_rows == case.get("expected_row_count"),
                f"expected={case.get('expected_row_count')} actual={actual_rows}",
            )
        )
    if case.get("min_row_count") is not None:
        checks.append(
            _check(
                "min_row_count",
                actual_rows is not None and actual_rows >= case.get("min_row_count"),
                f"min={case.get('min_row_count')} actual={actual_rows}",
            )
        )
    if case.get("max_row_count") is not None:
        checks.append(
            _check(
                "max_row_count",
                actual_rows is not None and actual_rows <= case.get("max_row_count"),
                f"max={case.get('max_row_count')} actual={actual_rows}",
            )
        )
    return checks


def _rag_checks(case: Dict[str, Any], state: Any, resolved_patient_id: Optional[str]) -> List[CheckResult]:
    checks: List[CheckResult] = []
    wants_rag = bool(
        case.get("expect_rag_tool")
        or case.get("expected_chunk_ids")
        or case.get("expected_chunk_text_contains")
        or case.get("expect_patient_scope")
    )
    if not wants_rag:
        return checks

    rag_result = _rag_result(state)
    chunks = rag_result.get("chunks") or []
    checks.append(
        _check("rag_chunks_present", bool(chunks), f"chunk_count={rag_result.get('chunk_count')}")
    )
    if not chunks:
        return checks

    chunk_ids = {str(c.get("chunk_id")) for c in chunks if isinstance(c, dict)}
    expected_ids = {str(x) for x in (case.get("expected_chunk_ids") or [])}
    if expected_ids:
        missing = sorted(expected_ids - chunk_ids)
        checks.append(
            _check("expected_chunk_ids", not missing, f"missing={missing} retrieved={sorted(chunk_ids)}")
        )

    text_fragments = case.get("expected_chunk_text_contains") or []
    if text_fragments:
        missing = [
            frag
            for frag in text_fragments
            if not any(_lower(frag) in _lower(c.get("chunk_text")) for c in chunks if isinstance(c, dict))
        ]
        checks.append(
            _check("expected_chunk_text_contains", not missing, f"missing={missing}")
        )

    if case.get("expect_patient_scope"):
        if not resolved_patient_id:
            checks.append(
                _check("rag_patient_scope", False, "resolved_patient_id missing")
            )
        else:
            scoped_ids = {str(c.get("patient_id")) for c in chunks if isinstance(c, dict)}
            checks.append(
                _check(
                    "rag_patient_scope",
                    scoped_ids == {str(resolved_patient_id)},
                    f"expected_patient={resolved_patient_id} retrieved={sorted(scoped_ids)}",
                )
            )
    return checks


def _sources_check(case: Dict[str, Any], response: Any) -> Optional[CheckResult]:
    expected = case.get("expected_sources") or []
    if not expected:
        return None
    sources = getattr(response, "sources", []) or []
    haystack = _lower(json.dumps(sources, default=str))
    missing = [s for s in expected if _lower(s) not in haystack]
    return _check("expected_sources", not missing, f"missing={missing}")


def _latency_check(case: Dict[str, Any], duration_ms: float, max_latency_ms: float) -> Optional[CheckResult]:
    limit = case.get("max_latency_ms") or max_latency_ms
    if not limit:
        return None
    return _check("max_latency_ms", duration_ms <= float(limit), f"duration_ms={duration_ms:.1f} limit={limit}")


def run_deterministic_checks(
    case: Dict[str, Any],
    response: Any,
    state: Any,
    resolved_patient_id: Optional[str],
    duration_ms: float,
    max_latency_ms: float = 0.0,
) -> List[CheckResult]:
    checks: List[CheckResult] = []
    checks.extend(_tools_check(case, state))
    intent = _intent_check(case, state)
    if intent:
        checks.append(intent)
    clarification = _clarification_check(case, response)
    if clarification:
        checks.append(clarification)
    dont_know = _dont_know_check(case, response)
    if dont_know:
        checks.append(dont_know)
    checks.extend(_answer_text_checks(case, response))
    checks.extend(_sql_checks(case, state))
    checks.extend(_rag_checks(case, state, resolved_patient_id))
    sources = _sources_check(case, response)
    if sources:
        checks.append(sources)
    latency = _latency_check(case, duration_ms, max_latency_ms)
    if latency:
        checks.append(latency)
    return checks
