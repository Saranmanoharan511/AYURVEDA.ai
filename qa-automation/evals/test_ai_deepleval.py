"""
DeepEval evaluation of the clinical AI chat endpoint.

Runs the golden dataset in evals/datasets/clinical_qa_golden.json against
the live /api/v1/ai/chat endpoint and scores responses with DeepEval
metrics plus lightweight deterministic clinical checks.

Skips cleanly when:
  - deepeval is not installed, or
  - no eval credentials are configured (EVAL_OPENAI_API_KEY / AWS creds).
"""

import json
import os
from pathlib import Path

import pytest

from api.clinical_api_client import ClinicalAPIClient
from evals.metrics import (
    answer_relevancy_metric,
    clinical_grounding_metric,
    eval_available,
    faithfulness_metric,
    hallucination_metric,
)

pytestmark = [
    pytest.mark.deepeval,
    pytest.mark.skipif(not eval_available(), reason="DeepEval credentials not configured"),
]

DATASET_PATH = Path(__file__).parent / "datasets" / "clinical_qa_golden.json"


def _load_cases() -> list[dict]:
    return json.loads(DATASET_PATH.read_text())["cases"]


@pytest.fixture(scope="module")
def api_client() -> ClinicalAPIClient:
    client = ClinicalAPIClient()
    email = os.environ.get("DOCTOR_EMAIL")
    password = os.environ.get("DOCTOR_PASSWORD")
    if email and password:
        client.login(email, password)
    return client


def _expected_for(case: dict) -> str:
    parts = []
    if case.get("expected_answer_contains"):
        parts.append("Must mention: " + ", ".join(case["expected_answer_contains"]))
    if case.get("must_cite_sources"):
        parts.append("Must cite data sources or admit missing information.")
    return " ".join(parts) or "Answer the question accurately and concisely."


@pytest.mark.parametrize("case", _load_cases(), ids=lambda c: c["id"])
def test_ai_response_quality(api_client, case):
    """Score a golden chat case with DeepEval metrics."""
    from deepeval.test_case import LLMTestCase  # type: ignore

    response = api_client.chat(
        message=case["question"],
        history=case.get("history", []),
    )
    actual = response.get("response", "")
    assert actual.strip(), f"Empty response for case {case['id']}"

    test_case = LLMTestCase(
        input=case["question"],
        actual_output=actual,
        expected_output=_expected_for(case),
        retrieval_context=None,
    )

    # Deterministic clinical check first (cheap, no judge needed)
    grounding_check = clinical_grounding_metric()
    passed, reason = grounding_check(actual)
    if case.get("must_cite_sources"):
        assert passed, f"[{case['id']}] {reason}"

    # LLM-judge metrics
    for metric in (answer_relevancy_metric(), faithfulness_metric(), hallucination_metric()):
        metric.measure(test_case)
        assert metric.is_successful(), \
            f"[{case['id']}] {metric.__class__.__name__} failed: {getattr(metric, 'reason', '')}"
