from pytest_bdd import given, parsers, then, when

from utils.auth import credentials_for_role, login


@when("I call the health endpoint")
def call_health(api_client, scenario_state):
    scenario_state["response"] = api_client.get("/api/v1/health")


@then(parsers.parse("the response status is {status:d}"))
def assert_response_status(scenario_state, status):
    response = scenario_state["response"]
    assert response.status_code == status, response.text


@then("the response status is healthy")
def assert_response_healthy(scenario_state):
    assert scenario_state["response"].json().get("status") == "healthy"


@given(parsers.parse("a {role} user with valid credentials"))
def set_role_credentials(scenario_state, role):
    scenario_state["credentials"] = credentials_for_role(role)


@when(parsers.parse("the user logs in with expected role {role}"))
def login_with_expected_role(api_client, scenario_state, role):
    credentials = scenario_state["credentials"]
    response = login(
        api_client,
        credentials["email"],
        credentials["password"],
        expected_role=role,
    )
    scenario_state["login_response"] = response
    if response.status_code == 200:
        scenario_state["token"] = response.json().get("access_token")


@then("the login response contains access token")
def assert_login_contains_access_token(scenario_state):
    response = scenario_state["login_response"]
    assert response.status_code == 200, response.text
    assert response.json().get("access_token")


@when(parsers.parse("the user calls the {endpoint} endpoint"))
def call_authenticated_endpoint(api_client, scenario_state, endpoint):
    token = scenario_state.get("token")
    assert token, "No access token available for authenticated request"
    api_client.set_token(token)
    scenario_state["response"] = api_client.get(endpoint)


@given(parsers.parse("a {role} user with invalid credentials"))
def set_invalid_role_credentials(scenario_state, role):
    credentials = credentials_for_role(role)
    credentials["password"] = "invalid-password"
    scenario_state["credentials"] = credentials


@when("the user attempts to login")
def attempt_login(api_client, scenario_state):
    credentials = scenario_state["credentials"]
    scenario_state["response"] = login(api_client, credentials["email"], credentials["password"])


@when(parsers.parse("the user calls the {endpoint} endpoint without a token"))
def call_endpoint_without_token(api_client, scenario_state, endpoint):
    api_client.clear_token()
    scenario_state["response"] = api_client.get(endpoint)
