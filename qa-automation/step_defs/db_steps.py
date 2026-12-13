from pytest_bdd import then

from utils.db import get_appointment_by_reason, get_consultation_by_reason


@then("the booking is persisted in the database")
def assert_booking_persisted_in_db(db_session, scenario_state):
    if "booking_slot" in scenario_state:
        slot = scenario_state["booking_slot"]
        reason = slot["reason"]
        scheduled_date = slot["date_key"]
        session = slot["session"]
    else:
        reason = scenario_state["booking_reason"]
        scheduled_date = scenario_state["booking_date"]
        session = scenario_state["booking_session"]

    consultation = get_consultation_by_reason(db_session, reason)
    appointment = get_appointment_by_reason(db_session, reason)

    assert consultation, f"No consultation found for reason: {reason}"
    assert appointment, f"No appointment found for reason: {reason}"
    assert consultation["consultation_status"] == "WAITING_FOR_CONSULTATION"
    assert appointment["status"] == "WAITING_FOR_CONSULTATION"
    assert str(appointment["scheduled_date"]) == scheduled_date
    assert appointment["session"] == session
