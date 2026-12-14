from pytest_bdd import then, when


@when("the E2E booking details are captured for the doctor workflow")
def capture_e2e_booking_details(patient_api_client, scenario_state):
    reason = scenario_state["booking_slot"]["reason"]
    patient = patient_api_client.get("/api/v1/clinical/patients/me").json()
    consultations = patient_api_client.get("/api/v1/clinical/patients/me/consultations").json()
    consultation = next((c for c in consultations if c.get("reason") == reason), None)
    assert consultation, f"Consultation not found for reason: {reason}"

    scenario_state["ui_booking_reason"] = reason
    scenario_state["ui_patient_client_id"] = patient["client_id"]
    scenario_state["ui_patient_name"] = patient["full_name"]
    scenario_state["workflow_consultation_id"] = consultation["id"]
    scenario_state["workflow_patient_id"] = consultation["patient_id"]


@when("I open the completed consultation from history")
def open_completed_consultation_from_history(scenario_state):
    scenario_state["patient_dashboard"].open_consultation_by_reason(scenario_state["booking_slot"]["reason"])


@then("the patient sees the consultation completed")
def assert_patient_sees_consultation_completed(scenario_state):
    scenario_state["patient_dashboard"].consultation_status_visible(
        scenario_state["booking_slot"]["reason"],
        "CONSULTATION COMPLETED",
    )


@then("the patient sees the intake summary")
def assert_patient_sees_intake_summary(scenario_state):
    page = scenario_state["patient_dashboard"]
    page.panel_text_visible("Consultation Summary")
    page.panel_text_visible("Prakriti")
    page.panel_text_visible("VATA")


@then("the patient sees the prescription in the summary")
def assert_patient_sees_prescription_in_summary(scenario_state):
    scenario_state["patient_dashboard"].panel_text_visible("Triphali Churna")
