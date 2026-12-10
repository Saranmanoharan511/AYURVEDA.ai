"""Step definitions: doctor_login.feature"""

import pytest
from pytest_bdd import given, when, then, parsers


@given("I am on the doctor login page")
def on_login_page(login_page):
    assert login_page.is_displayed(login_page.EMAIL_INPUT)


@when("I enter valid doctor credentials")
def enter_valid_credentials(login_page, doctor_credentials):
    login_page.type_text(login_page.EMAIL_INPUT, doctor_credentials["email"])
    login_page.type_text(login_page.PASSWORD_INPUT, doctor_credentials["password"])


@when("I enter an invalid password")
def enter_invalid_password(login_page, doctor_credentials):
    login_page.type_text(login_page.EMAIL_INPUT, doctor_credentials["email"])
    login_page.type_text(login_page.PASSWORD_INPUT, "definitely-wrong-password")


@when("I submit the login form")
def submit_login(login_page):
    login_page.click(login_page.SUBMIT_BUTTON)


@then("I should be redirected to the doctor dashboard")
def assert_dashboard(login_page):
    login_page.wait_for_url_contains("/doctor/dashboard", timeout=30)


@then("I should see a login error")
def assert_login_error(login_page):
    assert login_page.is_displayed(login_page.ERROR_MESSAGE, timeout=10) or \
        login_page.current_url().endswith("/doctor/login")


@then("I should remain on the login page")
def assert_still_login(login_page):
    assert "/doctor/login" in login_page.current_url()
