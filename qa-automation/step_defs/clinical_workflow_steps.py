from datetime import datetime, timezone

from pytest_bdd import given, parsers, then, when

from utils.booking import booking_payload, future_booking_date, unique_reason


@given("the patient and doctor API clients are authenticated")
def workflow_clients_authenticated(patient_api_client, doctor_api_client):
    assert patient_api_client
    assert doctor_api_client


@when("the patient books a consultation for the doctor workflow")
def book_workflow_consultation(patient_api_client, scenario_state, run_tag):
    payload = booking_payload(
        unique_reason("Clinical workflow", run_tag),
        run_tag.note("Automated clinical workflow regression"),
        future_booking_date(),
        "MORNING",
    )
    response = patient_api_client.post("/api/v1/clinical/consultations", json=payload)
    scenario_state["workflow_response"] = response
    if response.status_code == 201:
        data = response.json()
        scenario_state["workflow_consultation_id"] = data["id"]
        scenario_state["workflow_patient_id"] = data["patient_id"]


@when("the doctor starts the consultation")
def start_workflow_consultation(doctor_api_client, scenario_state):
    consultation_id = scenario_state["workflow_consultation_id"]
    scenario_state["workflow_response"] = doctor_api_client.put(
        f"/api/v1/clinical/consultations/{consultation_id}/status",
        json={"started_at": datetime.now(timezone.utc).isoformat()},
    )


@when("the doctor completes the consultation")
def complete_workflow_consultation(doctor_api_client, scenario_state):
    consultation_id = scenario_state["workflow_consultation_id"]
    scenario_state["workflow_response"] = doctor_api_client.put(
        f"/api/v1/clinical/consultations/{consultation_id}/status",
        json={
            "consultation_status": "CONSULTATION_COMPLETED",
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
    )


@when("the doctor saves intake data")
def save_workflow_intake(doctor_api_client, scenario_state, run_tag):
    consultation_id = scenario_state["workflow_consultation_id"]
    scenario_state["workflow_response"] = doctor_api_client.put(
        f"/api/v1/clinical/consultations/{consultation_id}/intake",
        json={
            "prakriti": "VATA",
            "vitals": {"height_cm": 170, "weight_kg": 70},
            "assessment": {"chief_complaint": "QA regression"},
            "panchakarma_notes": run_tag.note("QA regression intake"),
        },
    )


@when("the doctor adds a prescription")
def add_workflow_prescription(doctor_api_client, scenario_state, run_tag):
    consultation_id = scenario_state["workflow_consultation_id"]
    response = doctor_api_client.post(
        f"/api/v1/clinical/consultations/{consultation_id}/prescriptions",
        json={
            "name": "Triphala Churna",
            "aushadha_kala": "PRAGBHAKTA",
            "anupana": "Warm water",
            "notes": run_tag.note("QA regression prescription"),
        },
    )
    scenario_state["workflow_response"] = response
    if response.status_code == 201:
        scenario_state["workflow_prescription_id"] = response.json()["id"]


@when("the doctor deletes the prescription")
def delete_workflow_prescription(doctor_api_client, scenario_state):
    prescription_id = scenario_state["workflow_prescription_id"]
    scenario_state["workflow_response"] = doctor_api_client.delete(
        f"/api/v1/clinical/prescriptions/{prescription_id}"
    )


@then(parsers.parse("the workflow response status is {status:d}"))
def assert_workflow_response_status(scenario_state, status):
    response = scenario_state["workflow_response"]
    assert response.status_code == status, response.text
