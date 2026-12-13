from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class BookingModal(BasePage):
    def wait_until_open(self) -> str:
        return self.get_text(By.CSS_SELECTOR, "[data-testid='booking-modal-title']")

    def select_session(self, session: str):
        self.click(By.CSS_SELECTOR, f"[data-testid='booking-session-{session.lower()}']")

    def enter_reason(self, text: str):
        self.send_keys(By.CSS_SELECTOR, "[data-testid='booking-reason-input']", text)

    def enter_description(self, text: str):
        self.send_keys(By.CSS_SELECTOR, "[data-testid='booking-description-input']", text)

    def confirm(self):
        self.click(By.CSS_SELECTOR, "[data-testid='booking-confirm-button']")

    def wait_until_closed(self):
        self.wait.until(lambda d: not d.find_elements(By.CSS_SELECTOR, "[data-testid='booking-modal']"))
