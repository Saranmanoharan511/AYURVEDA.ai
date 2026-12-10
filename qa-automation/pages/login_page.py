"""
LoginPage - shared by doctor/patient/admin login screens.
The doctor login form uses name="email" / name="password" inputs.
"""

from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class LoginPage(BasePage):
    EMAIL_INPUT = (By.CSS_SELECTOR, "input[name='email'], input[type='email']")
    PASSWORD_INPUT = (By.CSS_SELECTOR, "input[name='password'], input[type='password']")
    SUBMIT_BUTTON = (By.CSS_SELECTOR, "button[type='submit']")
    ERROR_MESSAGE = (By.CSS_SELECTOR, ".text-red-600, [role='alert']")

    def open(self, path: str = "/doctor/login") -> None:
        super().open(path)
        self.wait_for_visible(self.EMAIL_INPUT)

    def login(self, email: str, password: str) -> None:
        self.type_text(self.EMAIL_INPUT, email)
        self.type_text(self.PASSWORD_INPUT, password)
        self.click(self.SUBMIT_BUTTON)

    def login_and_wait_for_dashboard(self, email: str, password: str, dashboard_path: str = "/doctor/dashboard") -> None:
        self.login(email, password)
        self.wait_for_url_contains(dashboard_path, timeout=30)
