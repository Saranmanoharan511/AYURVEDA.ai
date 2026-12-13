from pytest_bdd import given, parsers, then, when
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from pages.doctor_dashboard import DoctorDashboardPage
from pages.patient_dashboard import PatientDashboardPage
from pages.public_home import PublicHomePage
from utils.auth import credentials_for_role


@given("the public landing page is open")
def open_public_home(driver, frontend_url, scenario_state):
    page = PublicHomePage(driver, frontend_url)
    page.open()
    scenario_state["public_home"] = page


@when(parsers.parse("I select the {role} role tab"))
def select_role_tab(scenario_state, role):
    scenario_state["public_home"].select_role(role.capitalize())


@then(parsers.parse('the login title is "{title}"'))
def assert_login_title(scenario_state, title):
    assert scenario_state["public_home"].login_title() == title


@when(parsers.parse("I login with valid {role} credentials"))
def login_with_valid_credentials(scenario_state, role):
    credentials = credentials_for_role(role)
    page = scenario_state["public_home"]
    page.enter_email(credentials["email"])
    page.enter_password(credentials["password"])
    page.submit()


@then(parsers.parse("the {role} dashboard is displayed"))
def assert_dashboard_displayed(driver, frontend_url, role):
    WebDriverWait(driver, 20).until(EC.url_contains(f"/{role}/dashboard"))
    if role == "patient":
        page = PatientDashboardPage(driver, frontend_url)
        assert "Welcome" in page.welcome_text()
        assert page.consultations_heading() == "Consultations"
    elif role == "doctor":
        page = DoctorDashboardPage(driver, frontend_url)
        assert page.directory_heading() == "Patient Directory"
    else:
        raise ValueError(f"Unsupported dashboard role: {role}")


@given("the patient browser session is authenticated")
def authenticate_patient_browser(driver, frontend_url, patient_auth):
    driver.get(frontend_url)
    driver.execute_script(
        """
        localStorage.setItem('access_token', arguments[0]);
        localStorage.setItem('id_token', arguments[1]);
        if (arguments[2]) {
            localStorage.setItem('refresh_token', arguments[2]);
        }
        """,
        patient_auth["access_token"],
        patient_auth["id_token"],
        patient_auth.get("refresh_token") or "",
    )
