import calendar as cal
from datetime import date

from pytest_bdd import then, when

from components.booking_modal import BookingModal
from pages.patient_dashboard import PatientDashboardPage
from utils.booking import ui_booking_slot
from utils.db import get_booked_slots_for_patient


@when("I open the patient dashboard")
def open_patient_dashboard(driver, frontend_url, scenario_state):
    page = PatientDashboardPage(driver, frontend_url)
    page.open("patient/dashboard")
    page.wait_for_url_contains("/patient/dashboard")
    scenario_state["patient_dashboard"] = page


@when("I open the consultation booking tab")
def open_booking_tab(driver, frontend_url, scenario_state):
    page = PatientDashboardPage(driver, frontend_url)
    page.open_booking_tab()
    scenario_state["patient_dashboard"] = page


@when("I select an available booking date")
def select_booking_date(driver, frontend_url, scenario_state, patient_api_client, db_session, run_tag):
    patient = patient_api_client.get("/api/v1/clinical/patients/me").json()
    patient_id = patient["id"]
    today = date.today()
    last_day = cal.monthrange(today.year, today.month)[1]
    occupied = get_booked_slots_for_patient(
        db_session,
        patient_id,
        today.replace(day=1).isoformat(),
        today.replace(day=last_day).isoformat(),
    )
    slot = ui_booking_slot(occupied, run_tag=run_tag)
    scenario_state["booking_slot"] = slot
    scenario_state["patient_dashboard"].select_calendar_day(slot["date_key"])
    modal = BookingModal(driver, frontend_url)
    modal.wait_until_open()
    scenario_state["booking_modal"] = modal


@when("I choose a session and enter booking details")
def enter_booking_details(scenario_state):
    slot = scenario_state["booking_slot"]
    modal = scenario_state["booking_modal"]
    modal.select_session(slot["session"])
    modal.enter_reason(slot["reason"])
    modal.enter_description(slot["description"])


@when("I confirm the booking")
def confirm_booking(scenario_state):
    scenario_state["booking_modal"].confirm()


@then("the booking modal is closed")
def assert_booking_modal_closed(scenario_state):
    scenario_state["booking_modal"].wait_until_closed()


@then("the consultation appears in history")
def assert_consultation_in_history(scenario_state):
    scenario_state["patient_dashboard"].consultation_reason_visible(scenario_state["booking_slot"]["reason"])
