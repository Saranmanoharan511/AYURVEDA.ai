from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class DoctorDashboardPage(BasePage):
    def directory_heading(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='patient-directory-heading']")

    def open_directory(self):
        self.click(By.XPATH, "//button[normalize-space()='Patient Directory']")
        self.find_visible(By.CSS_SELECTOR, "[data-testid='patient-directory-heading']")

    def search_patients(self, text: str):
        self.send_keys(By.CSS_SELECTOR, "input[placeholder*='Search by patient name']", text)

    def open_patient_by_client_id(self, client_id: str):
        self.click(
            By.XPATH,
            f"//p[contains(text(), 'ID: {client_id}')]/ancestor::div[contains(@class, 'cursor-pointer')][1]",
        )
