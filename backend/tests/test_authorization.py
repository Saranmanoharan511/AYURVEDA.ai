"""
Authorization Tests

Unit tests for resource-level authorization helpers.
These tests use mocks/dicts and do not require a real database.
"""

import pytest
from unittest.mock import Mock
from uuid import uuid4

from app.core.authorization import (
    AuthorizationError,
    build_patient_context,
    check_admin_access,
    check_doctor_or_admin_access,
    check_doctor_patient_access,
    check_patient_ownership,
    get_authorized_patient_ids,
    verify_user_status,
)
from app.core.rbac import ROLE_ADMIN, ROLE_DOCTOR, ROLE_PATIENT


class TestPatientOwnership:
    def test_patient_can_access_own_resource(self):
        user = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        assert check_patient_ownership(user, user["user_id"]) is True

    def test_patient_cannot_access_other_patient_resource(self):
        user = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        with pytest.raises(AuthorizationError):
            check_patient_ownership(user, str(uuid4()))


class TestDoctorPatientAccess:
    def _db_with_consultation(self, found: bool):
        db = Mock()
        query = Mock()
        query.filter.return_value = query
        query.first.return_value = Mock() if found else None
        db.query.return_value = query
        return db

    def test_doctor_with_consultation_can_access_patient(self):
        doctor = {"doctor_id": str(uuid4()), "role": ROLE_DOCTOR}
        db = self._db_with_consultation(found=True)
        assert check_doctor_patient_access(doctor, str(uuid4()), db) is True

    def test_doctor_without_consultation_cannot_access_patient(self):
        doctor = {"doctor_id": str(uuid4()), "role": ROLE_DOCTOR}
        db = self._db_with_consultation(found=False)
        with pytest.raises(AuthorizationError):
            check_doctor_patient_access(doctor, str(uuid4()), db)

    def test_admin_can_access_any_patient(self):
        admin = {"role": ROLE_ADMIN}
        assert check_doctor_patient_access(admin, str(uuid4()), Mock()) is True

    def test_patient_can_access_own_records_only(self):
        patient = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        assert check_doctor_patient_access(patient, patient["user_id"], Mock()) is True
        with pytest.raises(AuthorizationError):
            check_doctor_patient_access(patient, str(uuid4()), Mock())


class TestAdminAccess:
    def test_admin_access_granted(self):
        assert check_admin_access({"role": ROLE_ADMIN}) is True

    def test_admin_access_denied_for_patient_and_doctor(self):
        with pytest.raises(AuthorizationError):
            check_admin_access({"role": ROLE_PATIENT})
        with pytest.raises(AuthorizationError):
            check_admin_access({"role": ROLE_DOCTOR})


class TestDoctorOrAdminAccess:
    def test_doctor_and_admin_granted_patient_denied(self):
        assert check_doctor_or_admin_access({"role": ROLE_DOCTOR}, Mock()) is True
        assert check_doctor_or_admin_access({"role": ROLE_ADMIN}, Mock()) is True
        with pytest.raises(AuthorizationError):
            check_doctor_or_admin_access({"role": ROLE_PATIENT}, Mock())


class TestAuthorizedPatientIds:
    def test_patient_gets_own_id(self):
        user = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        assert get_authorized_patient_ids(user, Mock()) == [user["user_id"]]

    def test_doctor_dict_scope_is_empty_without_user_record(self):
        assert get_authorized_patient_ids({"doctor_id": str(uuid4()), "role": ROLE_DOCTOR}, Mock()) == []

    def test_admin_gets_all_patient_ids(self):
        patient_id = uuid4()
        db = Mock()
        db.query.return_value.all.return_value = [Mock(id=patient_id)]
        assert get_authorized_patient_ids({"role": ROLE_ADMIN}, db) == [str(patient_id)]


class TestUserStatusVerification:
    def _user(self, status: str):
        user = Mock()
        user.status = status
        return user

    def test_active_user_passes(self):
        assert verify_user_status(self._user("active")) is True

    def test_non_active_user_denied(self):
        with pytest.raises(AuthorizationError):
            verify_user_status(self._user("blocked"))
        with pytest.raises(AuthorizationError):
            verify_user_status(self._user("suspended"))


class TestPatientContextBuilding:
    def test_patient_context_full_for_own_id(self):
        user = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        context = build_patient_context(user, user["user_id"], Mock())
        assert context["authorized"] is True
        assert context["access_level"] == "full"

    def test_patient_context_denied_for_other_id(self):
        user = {"user_id": str(uuid4()), "role": ROLE_PATIENT}
        with pytest.raises(AuthorizationError):
            build_patient_context(user, str(uuid4()), Mock())

    def test_doctor_and_admin_contexts(self):
        doctor_context = build_patient_context({"role": ROLE_DOCTOR}, str(uuid4()), Mock())
        admin_context = build_patient_context({"role": ROLE_ADMIN}, str(uuid4()), Mock())
        assert doctor_context["access_level"] == "doctor"
        assert admin_context["access_level"] == "admin"


class TestRAGPatientScope:
    def test_rag_retrieval_requires_patient_id(self):
        from app.services.rag_service import RAGService

        rag_service = RAGService()
        with pytest.raises(ValueError, match="Patient ID is required"):
            rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id=None,
                db=Mock(),
            )


class TestAPIEndpointAuthorization:
    def test_patient_endpoint_requires_auth(self):
        from fastapi.testclient import TestClient
        from app.main import app

        response = TestClient(app).get("/api/v1/clinical/patients/me")
        assert response.status_code == 401

    def test_doctor_endpoint_requires_auth(self):
        from fastapi.testclient import TestClient
        from app.main import app

        response = TestClient(app).get("/api/v1/clinical/doctors/me")
        assert response.status_code == 401

    def test_admin_endpoint_requires_auth(self):
        from fastapi.testclient import TestClient
        from app.main import app

        response = TestClient(app).get("/api/v1/admin/users")
        assert response.status_code == 401
