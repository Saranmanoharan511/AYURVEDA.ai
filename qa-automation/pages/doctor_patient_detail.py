from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC

from pages.base_page import BasePage


class DoctorPatientDetailPage(BasePage):
    def select_consultation(self, reason: str):
        self.click(By.XPATH, f"//button[contains(., '{reason}')]")

    def start_consultation(self):
        self.click(By.XPATH, "//button[contains(normalize-space(.), 'Start Consultation')]")

    def end_consultation(self):
        end_button = "//button[contains(normalize-space(.), 'End Consultation') and not(@disabled)]"
        self.wait.until(EC.element_to_be_clickable((By.XPATH, end_button)))
        self.find_visible(By.XPATH, end_button).click()

    def consultation_completed_visible(self):
        return self.find_visible(By.XPATH, "//*[contains(text(), 'CONSULTATION COMPLETED')]")

    def consultation_summary_visible(self):
        return self.find_visible(By.XPATH, "//*[contains(text(), 'Consultation Summary')]")
