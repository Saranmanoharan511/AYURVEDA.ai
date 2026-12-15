from pytest_bdd import given, parsers, then, when

from pages.doctor_dashboard import DoctorDashboardPage
from pages.doctor_patient_detail import DoctorPatientDetailPage
from utils.auth import credentials_for_role
from utils.booking import booking_payload, future_booking_date, unique_reason


@given("the doctor browser session is authenticated")
def authenticate_doctor_browser(driver, frontend_url, doctor_auth):
    driver.get(frontend_url)
    driver.execute_script(
        """
        localStorage.setItem('access_token', arguments[0]);
        localStorage.setItem('id_token', arguments[1]);
        if (arguments[2]) {
            localStorage.setItem('refresh_token', arguments[2]);
        }
        """,
        doctor_auth["access_token"],
        doctor_auth["id_token"],
        doctor_auth.get("refresh_token") or "",
    )


@when("the patient books a consultation for the UI workflow")
def book_ui_workflow_consultation(patient_api_client, scenario_state, run_tag):
    payload = booking_payload(
        unique_reason("Clinical UI workflow", run_tag),
        run_tag.note("Automated UI workflow regression"),
        future_booking_date(),
        "MORNING",
    )
    scenario_state["ui_booking_response"] = patient_api_client.post(
        "/api/v1/clinical/consultations",
        json=payload,
    )
    scenario_state["ui_booking_reason"] = payload["reason"]
    patient = patient_api_client.get("/api/v1/clinical/patients/me").json()
    scenario_state["ui_patient_client_id"] = patient["client_id"]
    scenario_state["ui_patient_name"] = patient["full_name"]


@then(parsers.parse("the UI booking status is {status:d}"))
def assert_ui_booking_status(scenario_state, status):
    response = scenario_state["ui_booking_response"]
    assert response.status_code == status, response.text


@when("I open the doctor dashboard")
def open_doctor_dashboard(driver, frontend_url, scenario_state):
    page = DoctorDashboardPage(driver, frontend_url)
    page.open("doctor/dashboard")
    page.wait_for_url_contains("/doctor/dashboard")
    scenario_state["doctor_dashboard"] = page


@when("I open the patient directory")
def open_patient_directory(scenario_state):
    scenario_state["doctor_dashboard"].open_directory()


@when("I search for the booked patient")
def search_booked_patient(scenario_state):
    scenario_state["doctor_dashboard"].search_patients(scenario_state["ui_patient_client_id"])


@when("I open the booked patient profile")
def open_booked_patient_profile(driver, frontend_url, scenario_state):
    scenario_state["doctor_dashboard"].open_patient_by_client_id(scenario_state["ui_patient_client_id"])
    page = DoctorPatientDetailPage(driver, frontend_url)
    page.wait_for_url_contains("/doctor/patient/")
    scenario_state["patient_detail"] = page


@when("I select the booked consultation")
def select_booked_consultation(scenario_state):
    scenario_state["patient_detail"].select_consultation(scenario_state["ui_booking_reason"])


@when("I start the consultation from the UI")
def start_consultation_from_ui(scenario_state):
    scenario_state["patient_detail"].start_consultation()


@when("I end the consultation from the UI")
def end_consultation_from_ui(scenario_state):
    scenario_state["patient_detail"].end_consultation()


@then("the consultation status is completed in the UI")
def assert_consultation_completed_in_ui(scenario_state):
    scenario_state["patient_detail"].consultation_completed_visible()


@then("the consultation summary is visible")
def assert_consultation_summary_visible(scenario_state):
    scenario_state["patient_detail"].consultation_summary_visible()
