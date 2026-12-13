from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class DoctorDashboardPage(BasePage):
    def directory_heading(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='patient-directory-heading']")
