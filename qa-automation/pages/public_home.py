from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class PublicHomePage(BasePage):
    def open(self):
        super().open("/")

    def select_role(self, role: str):
        self.click(By.CSS_SELECTOR, f"[data-testid='login-role-{role.lower()}']")

    def login_title(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='login-title']")

    def enter_email(self, email: str):
        self.send_keys(By.CSS_SELECTOR, "[data-testid='login-email']", email)

    def enter_password(self, password: str):
        self.send_keys(By.CSS_SELECTOR, "[data-testid='login-password']", password)

    def submit(self):
        self.click(By.CSS_SELECTOR, "[data-testid='login-submit']")
