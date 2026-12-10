"""
Shared fixtures for BDD step definitions.

`doctor_dashboard` logs in via the UI once per test and returns the
DoctorDashboardPage ready for interaction.
"""

import pytest

from pages.login_page import LoginPage
from pages.doctor_dashboard_page import DoctorDashboardPage


@pytest.fixture
def login_page(driver, app_base_url):
    page = LoginPage(driver, app_base_url)
    page.open("/doctor/login")
    return page


@pytest.fixture
def doctor_dashboard(driver, app_base_url, doctor_credentials):
    login = LoginPage(driver, app_base_url)
    login.login_and_wait_for_dashboard(
        doctor_credentials["email"],
        doctor_credentials["password"],
    )
    dashboard = DoctorDashboardPage(driver, app_base_url)
    dashboard.wait_for_visible(dashboard.PAGE_TITLE, timeout=30)
    return dashboard
