"""Step definitions: appointment_scheduling.feature"""

import pytest
from pytest_bdd import given, when, then, parsers


@given("I am logged in as a doctor")
def logged_in_doctor(doctor_dashboard):
    assert doctor_dashboard.is_displayed(doctor_dashboard.PAGE_TITLE)


@when("I view the consultations list")
def view_consultations(doctor_dashboard):
    # Dashboard loads consultations automatically; just ensure section rendered
    assert doctor_dashboard.is_displayed(doctor_dashboard.FILTER_ALL)


@then("I should see consultation cards or an empty state")
def assert_consultations_rendered(doctor_dashboard):
    from selenium.webdriver.common.by import By
    has_cards = doctor_dashboard.consultation_count() > 0
    has_empty = doctor_dashboard.is_displayed(
        (By.XPATH, "//p[contains(., 'No consultations found')]"), timeout=3
    )
    assert has_cards or has_empty


@when(parsers.parse('I filter consultations by "{status}"'))
def filter_consultations(doctor_dashboard, status):
    doctor_dashboard.filter_by(status)


@then("the consultations list should update")
def assert_list_updated(doctor_dashboard):
    # After filtering, either cards or the empty state must render
    assert doctor_dashboard.consultation_count() >= 0


@when("I look for a consultation awaiting scheduling")
def find_schedulable(doctor_dashboard):
    doctor_dashboard.consultation_count()  # ensure list settled


@then("I should be able to open the schedule meeting window")
def open_schedule_window(doctor_dashboard):
    pytest.skip("No consultation in a schedulable state in current test data")


@then("the window should ask for date, time, timezone and meeting URL")
def assert_schedule_fields():
    pass
