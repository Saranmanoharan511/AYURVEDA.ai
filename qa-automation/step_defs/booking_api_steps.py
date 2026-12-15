from datetime import date, timedelta

from pytest_bdd import given, parsers, then, when

from utils.booking import booking_payload, future_booking_date, unique_reason


@given("the patient API client is authenticated")
def patient_api_authenticated(patient_api_client):
    assert patient_api_client


def _post_booking(patient_api_client, scenario_state, payload, key="booking_response"):
    scenario_state[key] = patient_api_client.post("/api/v1/clinical/consultations", json=payload)


@when(parsers.parse("the patient books a consultation for a future date in the {session} session"))
def book_future_slot(patient_api_client, scenario_state, session, run_tag):
    scheduled_date = future_booking_date()
    reason = unique_reason("API smoke booking", run_tag)
    payload = booking_payload(
        reason,
        run_tag.note("Automated API smoke booking"),
        scheduled_date,
        session,
    )
    _post_booking(patient_api_client, scenario_state, payload)
    scenario_state["booking_reason"] = reason
    scenario_state["booking_date"] = scheduled_date
    scenario_state["booking_session"] = session


@when(parsers.parse("the patient attempts to book with an empty reason for a future date in the {session} session"))
def book_empty_reason(patient_api_client, scenario_state, session, run_tag):
    payload = booking_payload("", run_tag.note("Automated API smoke booking"), future_booking_date(), session)
    _post_booking(patient_api_client, scenario_state, payload)


@when("the patient attempts to book with a scheduled date but no session")
def book_missing_session(patient_api_client, scenario_state, run_tag):
    payload = booking_payload(
        unique_reason("API smoke booking", run_tag),
        run_tag.note("Automated API smoke booking"),
        future_booking_date(),
    )
    _post_booking(patient_api_client, scenario_state, payload)


@when(parsers.parse("the patient attempts to book for a past date in the {session} session"))
def book_past_date(patient_api_client, scenario_state, session, run_tag):
    payload = booking_payload(
        unique_reason("API smoke booking", run_tag),
        run_tag.note("Automated API smoke booking"),
        (date.today() - timedelta(days=1)).isoformat(),
        session,
    )
    _post_booking(patient_api_client, scenario_state, payload)


@when("the patient attempts to book the same date and session again")
def book_duplicate_slot(patient_api_client, scenario_state, run_tag):
    payload = booking_payload(
        unique_reason("API smoke booking", run_tag),
        run_tag.note("Automated API smoke booking"),
        scenario_state["booking_date"],
        scenario_state["booking_session"],
    )
    _post_booking(patient_api_client, scenario_state, payload, key="duplicate_booking_response")


@then(parsers.parse("the booking response status is {status:d}"))
def assert_booking_status(scenario_state, status):
    response = scenario_state["booking_response"]
    assert response.status_code == status, response.text


@then(parsers.parse('the booking consultation status is "{status}"'))
def assert_booking_consultation_status(scenario_state, status):
    assert scenario_state["booking_response"].json().get("consultation_status") == status


@then(parsers.parse('the booking error detail is "{detail}"'))
def assert_booking_error_detail(scenario_state, detail):
    assert scenario_state["booking_response"].json().get("detail") == detail


@then(parsers.parse("the duplicate booking response status is {status:d}"))
def assert_duplicate_booking_status(scenario_state, status):
    response = scenario_state["duplicate_booking_response"]
    assert response.status_code == status, response.text


@then("the duplicate booking error detail contains already booked")
def assert_duplicate_booking_detail(scenario_state):
    detail = scenario_state["duplicate_booking_response"].json().get("detail", "")
    assert "already have a consultation booked" in detail
