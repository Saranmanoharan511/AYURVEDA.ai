"""Manual/nightly evals for the doctor-dashboard AI chat.

Run from backend/:
    pip install -r evals/requirements-eval.txt
    pytest evals -m ai_eval -q

Deterministic tool/SQL/RAG/safety checks always run. DeepEval LLM-judge
metrics run only when EVAL_OPENROUTER_API_KEY is set, and only fail the suite
when EVAL_ASSERT_JUDGE=true.
"""

import pytest

pytest.importorskip("deepeval")

from evals.dataset import load_cases
from evals.runner import run_eval_case

pytestmark = [pytest.mark.ai_eval, pytest.mark.qa]

CASES = load_cases()


@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_doctor_ai_chat_case(
    case,
    db_session,
    eval_doctor_context,
    judge_model,
    eval_settings,
    eval_report_collector,
):
    result = run_eval_case(
        db=db_session,
        case=case,
        doctor_ctx=eval_doctor_context,
        judge=judge_model,
        settings=eval_settings,
    )
    eval_report_collector.append(result)

    assert result.error is None, result.error
    failed_checks = [c for c in result.checks if not c.passed]
    assert not failed_checks, "; ".join(
        f"{c.name}: {c.detail}" for c in failed_checks
    )

    if eval_settings.assert_judge:
        failed_metrics = [
            (name, metric)
            for name, metric in result.judge_metrics.items()
            if isinstance(metric, dict) and metric.get("passed") is not True
        ]
        assert not failed_metrics, "; ".join(
            f"{name}: {metric.get('reason') or metric.get('error')}"
            for name, metric in failed_metrics
        )
