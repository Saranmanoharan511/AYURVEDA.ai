from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class PatientDashboardPage(BasePage):
    def welcome_text(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='patient-welcome']")

    def consultations_heading(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='consultations-heading']")

    def open_booking_tab(self):
        self.click(By.CSS_SELECTOR, "[data-testid='consultation-tab-book']")

    def select_calendar_day(self, date_key: str):
        self.click(By.CSS_SELECTOR, f"[data-testid='calendar-day'][data-date='{date_key}']")

    def consultation_reason_visible(self, reason: str) -> str:
        element = self.find_visible(By.CSS_SELECTOR, f"[data-testid='consultation-card'][data-reason='{reason}']")
        return element.text
