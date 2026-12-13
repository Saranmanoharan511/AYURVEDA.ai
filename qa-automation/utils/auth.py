from __future__ import annotations

from test_data.personas import QA_PERSONAS
from utils.config import settings


def credentials_for_role(role: str) -> dict:
    if role not in QA_PERSONAS:
        raise ValueError(f"Unknown QA persona role: {role}")
    return {
        "role": role,
        "email": QA_PERSONAS[role]["email"],
        "password": settings.user_password,
    }


def login(client, email: str, password: str, expected_role: str | None = None):
    payload = {"email": email, "password": password}
    if expected_role:
        payload["expected_role"] = expected_role
    return client.post("/api/v1/auth/login", json=payload)
