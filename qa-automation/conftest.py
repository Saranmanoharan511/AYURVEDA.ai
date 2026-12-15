import json

import pytest
import allure
from selenium import webdriver
from selenium.webdriver.chrome.options import Options

from api.client import APIClient
from utils.auth import credentials_for_role, login
from utils.config import settings
from utils.db import get_session_factory
from utils.db_cleanup import cleanup_run_data
from utils.run_context import RunTag


@pytest.fixture
def api_client():
    return APIClient()


@pytest.fixture
def scenario_state():
    return {}


@pytest.fixture
def run_tag():
    return RunTag()


@pytest.fixture(autouse=True)
def qa_test_data_cleanup(request, run_tag, scenario_state):
    yield
    if not settings.cleanup_enabled or not settings.database_url:
        return

    rep_call = getattr(request.node, "rep_call", None)
    failed = rep_call is not None and getattr(rep_call, "failed", False)
    if failed:
        created = {
            key: value
            for key, value in scenario_state.items()
            if isinstance(value, (str, int))
            and (
                key.endswith("_id")
                or any(token in key for token in ("reason", "object_key", "upload_url", "filename"))
            )
        }
        allure.attach(
            json.dumps({"tag": run_tag.tag, "run_id": run_tag.run_id, "created": created}, indent=2),
            name="qa-run-data",
            attachment_type=allure.attachment_type.JSON,
        )
        print(f"\n[QA] Keeping tagged test data for debugging: {run_tag.tag}")
        return

    try:
        counts = cleanup_run_data(run_tag.run_id, dry_run=False)
        if counts.get("matched_consultations"):
            print(f"\n[QA] Cleaned tagged test data {run_tag.tag}: {counts}")
    except Exception as exc:  # never fail the test because of cleanup
        print(f"\n[QA] Cleanup skipped/failed for {run_tag.tag}: {exc}")


@pytest.fixture(scope="session")
def patient_auth():
    client = APIClient()
    credentials = credentials_for_role("patient")
    response = login(client, credentials["email"], credentials["password"], expected_role="patient")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session")
def patient_api_client(patient_auth):
    client = APIClient()
    client.set_token(patient_auth["access_token"])
    return client


@pytest.fixture(scope="session")
def doctor_auth():
    client = APIClient()
    credentials = credentials_for_role("doctor")
    response = login(client, credentials["email"], credentials["password"], expected_role="doctor")
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session")
def doctor_api_client(doctor_auth):
    client = APIClient()
    client.set_token(doctor_auth["access_token"])
    return client


@pytest.fixture
def db_session():
    SessionLocal = get_session_factory()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def frontend_url():
    return settings.frontend_url


@pytest.fixture
def driver(request):
    options = Options()
    if settings.headless:
        options.add_argument("--headless=new")
    options.add_argument("--window-size=1920,1080")
    options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    driver = webdriver.Chrome(options=options)
    yield driver
    rep_call = getattr(request.node, "rep_call", None)
    if rep_call is not None and getattr(rep_call, "failed", False):
        allure.attach(
            driver.get_screenshot_as_png(),
            name="failure.png",
            attachment_type=allure.attachment_type.PNG,
        )
    driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
