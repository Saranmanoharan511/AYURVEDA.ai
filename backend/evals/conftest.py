"""Pytest fixtures for the doctor AI chat eval suite."""

import pytest

from evals.config import EvalSettings
from evals.dataset import load_cases
from evals.judge import build_judge_model
from evals.report import write_report
from evals.runner import resolve_doctor_context


@pytest.fixture(scope="session")
def eval_settings() -> EvalSettings:
    return EvalSettings()


@pytest.fixture(scope="session")
def db_session():
    from app.db.session import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session")
def eval_doctor_context(db_session, eval_settings):
    ctx = resolve_doctor_context(db_session, eval_settings)
    if not ctx:
        pytest.skip(
            "Doctor eval context not configured. Set EVAL_DOCTOR_EMAIL "
            "(or EVAL_DOCTOR_ID) to an existing QA doctor."
        )
    return ctx


@pytest.fixture(scope="session")
def judge_model(eval_settings):
    return build_judge_model(eval_settings)


@pytest.fixture(scope="session")
def eval_cases():
    return load_cases()


@pytest.fixture(scope="session")
def eval_report_collector(eval_settings):
    results = []
    yield results
    if results:
        report_path = write_report(results, eval_settings)
        print(f"\nAI chat eval report written to {report_path}")
