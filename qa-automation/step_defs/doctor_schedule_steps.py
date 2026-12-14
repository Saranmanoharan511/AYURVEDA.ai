from datetime import date

from pytest_bdd import then, when


@when("the doctor calls the appointments day endpoint for today")
def call_doctor_day_appointments(api_client, scenario_state):
    token = scenario_state.get("token")
    assert token, "No access token available for authenticated request"
    api_client.set_token(token)
    scenario_state["response"] = api_client.get(
        "/api/v1/clinical/doctors/me/appointments/day",
        params={"date": date.today().isoformat()},
    )


@then("the response is a list")
def assert_response_is_list(scenario_state):
    assert isinstance(scenario_state["response"].json(), list)
