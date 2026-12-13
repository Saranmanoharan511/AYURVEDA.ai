"""
Tests for Document API authorization and S3 URL generation.

AWS-dependent integration tests are deferred; these tests use mocks only.
"""

import pytest
from unittest.mock import Mock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


# ============ Authorization Tests ============

def test_get_presigned_upload_url_unauthorized():
    response = client.post(
        "/api/v1/documents/upload-url",
        json={
            "filename": "test.pdf",
            "content_type": "application/pdf",
            "document_type": "medical_report",
        },
    )
    assert response.status_code == 401


def test_save_document_metadata_unauthorized():
    response = client.post(
        "/api/v1/documents/metadata",
        json={
            "object_key": "documents/test.pdf",
            "original_filename": "test.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
            "document_type": "medical_report",
        },
    )
    assert response.status_code == 401


def test_get_presigned_download_url_unauthorized():
    response = client.post(
        "/api/v1/documents/download-url",
        json={"object_key": "documents/test.pdf"},
    )
    assert response.status_code == 401


def test_upload_report_unauthorized():
    response = client.post(
        "/api/v1/documents/reports",
        json={
            "consultation_id": str(uuid4()),
            "patient_id": str(uuid4()),
            "report_type": "prescription",
            "original_filename": "prescription.pdf",
            "content_type": "application/pdf",
            "file_size": 1024,
        },
    )
    assert response.status_code == 401


# ============ S3 Service Unit Tests ============

@patch("app.services.s3_service.boto3.client")
def test_s3_presigned_upload_url_uses_object_key(mock_boto3_client):
    mock_client = Mock()
    mock_boto3_client.return_value = mock_client
    mock_client.generate_presigned_url.return_value = (
        "https://test-bucket.s3.amazonaws.com/documents/test.pdf?signature=xyz"
    )

    from app.services.s3_service import S3Service

    service = S3Service()
    service.bucket_name = "test-bucket"

    url = service.generate_presigned_upload_url(
        object_key="documents/test.pdf",
        content_type="application/pdf",
    )

    mock_client.generate_presigned_url.assert_called_once()
    _, kwargs = mock_client.generate_presigned_url.call_args
    assert kwargs["Params"]["Bucket"] == "test-bucket"
    assert kwargs["Params"]["Key"] == "documents/test.pdf"
    assert kwargs["Params"]["ContentType"] == "application/pdf"
    assert "test.pdf" in url


# ============ Deferred Infrastructure Tests ============

def test_s3_integration_deferred():
    pytest.skip("S3 integration test deferred - requires AWS infrastructure")


def test_sqs_integration_deferred():
    pytest.skip("SQS integration test deferred - requires AWS infrastructure")


def test_ses_integration_deferred():
    pytest.skip("SES integration test deferred - requires AWS infrastructure")


def test_email_worker_deferred():
    pytest.skip("Email worker test deferred - requires AWS infrastructure")
