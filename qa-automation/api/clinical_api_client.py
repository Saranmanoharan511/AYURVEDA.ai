"""
Lightweight REST client for the Ayurveda backend - used for test data
setup/cleanup and direct chat-endpoint testing without a browser.
"""

import os
from typing import Any, Optional

import requests


class ClinicalAPIClient:
    def __init__(self, base_url: Optional[str] = None, token: Optional[str] = None):
        self.base_url = (base_url or os.environ.get("API_BASE_URL", "http://localhost:8000")).rstrip("/")
        self.session = requests.Session()
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"

    # -- auth -----------------------------------------------------------------

    def login(self, email: str, password: str) -> dict:
        resp = self.session.post(
            f"{self.base_url}/api/v1/auth/login",
            json={"email": email, "password": password},
            timeout=30,
        )
        resp.raise_for_status()
        data = resp.json()
        token = data.get("access_token")
        if token:
            self.session.headers["Authorization"] = f"Bearer {token}"
        return data

    # -- clinical --------------------------------------------------------------

    def doctor_me(self) -> dict:
        return self._get("/api/v1/clinical/doctors/me")

    def doctor_consultations(self, status_filter: Optional[str] = None) -> list:
        params = {"status_filter": status_filter} if status_filter else {}
        return self._get("/api/v1/clinical/doctors/me/consultations", params=params)

    def consultation(self, consultation_id: str) -> dict:
        return self._get(f"/api/v1/clinical/consultations/{consultation_id}")

    def update_consultation_status(self, consultation_id: str, status: str) -> dict:
        return self.session.put(
            f"{self.base_url}/api/v1/clinical/consultations/{consultation_id}/status",
            json={"consultation_status": status},
            timeout=30,
        ).json()

    # -- AI chat ---------------------------------------------------------------

    def chat(
        self,
        message: str,
        patient_id: Optional[str] = None,
        consultation_id: Optional[str] = None,
        history: Optional[list] = None,
    ) -> dict:
        payload: dict[str, Any] = {
            "message": message,
            "context": {},
            "history": history or [],
        }
        if patient_id:
            payload["patient_id"] = patient_id
        if consultation_id:
            payload["consultation_id"] = consultation_id
        resp = self.session.post(
            f"{self.base_url}/api/v1/ai/chat", json=payload, timeout=180
        )
        resp.raise_for_status()
        return resp.json()

    # -- helpers ----------------------------------------------------------------

    def _get(self, path: str, params: Optional[dict] = None) -> Any:
        resp = self.session.get(f"{self.base_url}{path}", params=params, timeout=30)
        resp.raise_for_status()
        return resp.json()

    def health(self) -> dict:
        return self._get("/api/v1/health")
