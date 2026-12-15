import requests
from pathlib import Path

from pytest_bdd import parsers, then, when

REPORT_PATH = Path(__file__).resolve().parents[1] / "test_data" / "files" / "qa_sample_report.pdf"


@when("the doctor requests a report upload for the booked consultation")
def request_report_upload(doctor_api_client, scenario_state, run_tag):
    filename = run_tag.filename(REPORT_PATH.name)
    response = doctor_api_client.post(
        "/api/v1/documents/reports",
        json={
            "consultation_id": scenario_state["workflow_consultation_id"],
            "patient_id": scenario_state["workflow_patient_id"],
            "report_type": "medical_report",
            "original_filename": filename,
            "content_type": "application/pdf",
            "file_size": REPORT_PATH.stat().st_size,
        },
    )
    scenario_state["workflow_response"] = response
    if response.status_code == 200:
        data = response.json()
        scenario_state["workflow_report_id"] = data["report_id"]
        scenario_state["workflow_upload_url"] = data["upload_url"]
        scenario_state["workflow_object_key"] = data.get("object_key")
        scenario_state["workflow_report_filename"] = filename


@when("the test uploads the report file to the presigned URL")
def upload_report_to_presigned_url(scenario_state):
    response = requests.put(
        scenario_state["workflow_upload_url"],
        data=REPORT_PATH.read_bytes(),
        headers={"Content-Type": "application/pdf"},
        timeout=60,
    )
    scenario_state["presigned_upload_status"] = response.status_code
    scenario_state["presigned_upload_text"] = response.text[:500]


@when("the doctor confirms the report upload")
def confirm_report_upload(doctor_api_client, scenario_state):
    scenario_state["workflow_response"] = doctor_api_client.post(
        f"/api/v1/documents/reports/{scenario_state['workflow_report_id']}/confirm"
    )


@when("the doctor fetches the consultation reports")
def fetch_consultation_reports(doctor_api_client, scenario_state):
    scenario_state["workflow_response"] = doctor_api_client.get(
        f"/api/v1/clinical/consultations/{scenario_state['workflow_consultation_id']}/reports"
    )


@then(parsers.parse("the presigned upload status is {status:d}"))
def assert_presigned_upload_status(scenario_state, status):
    assert scenario_state["presigned_upload_status"] == status, scenario_state.get("presigned_upload_text")


@then("the consultation reports include the uploaded report")
def assert_consultation_reports_include_uploaded(scenario_state):
    report_id = scenario_state["workflow_report_id"]
    reports = scenario_state["workflow_response"].json()
    assert any(str(report.get("id")) == report_id for report in reports), reports
