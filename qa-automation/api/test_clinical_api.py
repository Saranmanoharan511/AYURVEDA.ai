"""
API-level tests - no browser required.
Run: pytest api/ -m api
"""

import os

import pytest

from api.clinical_api_client import ClinicalAPIClient

pytestmark = pytest.mark.api


@pytest.fixture(scope="module")
def client() -> ClinicalAPIClient:
    c = ClinicalAPIClient()
    c.login(os.environ["DOCTOR_EMAIL"], os.environ["DOCTOR_PASSWORD"])
    return c


def test_health(client):
    data = client.health()
    assert data.get("status") in ("healthy", "ok", "UP", True) or "status" in data


def test_doctor_profile(client):
    me = client.doctor_me()
    assert me.get("id") or me.get("name")


def test_doctor_consultations_list(client):
    consults = client.doctor_consultations()
    assert isinstance(consults, list)


def test_ai_chat_patient_count(client):
    """Smoke: the chat endpoint returns a grounded response for a count query."""
    resp = client.chat("How many patients do I have?")
    assert resp.get("response", "").strip()
    assert resp.get("tool_executions"), "Expected sql_tool to be used"
