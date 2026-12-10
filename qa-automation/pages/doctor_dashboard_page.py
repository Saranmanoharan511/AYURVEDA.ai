"""
DoctorDashboardPage - consultations list, status filters, schedule meeting,
and the floating AI chat entry point.
"""

from selenium.webdriver.common.by import By

from pages.base_page import BasePage
from components.modal import Modal


class DoctorDashboardPage(BasePage):
    PAGE_TITLE = (By.XPATH, "//h1[contains(., 'Dashboard') or contains(., 'Doctor')]")
    AI_CHAT_BUTTON = (By.XPATH, "//button[contains(., 'AI Chat')]")
    LOGOUT_BUTTON = (By.XPATH, "//button[contains(., 'Logout')]")

    # Status filter buttons inside the Consultations card
    FILTER_ALL = (By.XPATH, "//button[normalize-space()='All']")
    FILTER_WAITING = (By.XPATH, "//button[normalize-space()='Waiting']")
    FILTER_SCHEDULED = (By.XPATH, "//button[normalize-space()='Scheduled']")
    FILTER_COMPLETED = (By.XPATH, "//button[normalize-space()='Completed']")

    CONSULTATION_CARDS = (By.XPATH, "//div[contains(@class,'border rounded-lg') and .//span[contains(@class,'rounded-full')]]")
    SCHEDULE_MEETING_BUTTON = (By.XPATH, "//button[contains(., 'Schedule Meeting')]")

    def open(self) -> None:
        super().open("/doctor/dashboard")
        self.wait_for_visible(self.PAGE_TITLE, timeout=30)

    # -- consultations --------------------------------------------------------

    def consultation_count(self) -> int:
        self.driver.implicitly_wait(2)
        try:
            cards = self.driver.find_elements(*self.CONSULTATION_CARDS)
            return len(cards)
        finally:
            self.driver.implicitly_wait(0)

    def filter_by(self, name: str) -> None:
        mapping = {
            "all": self.FILTER_ALL,
            "waiting": self.FILTER_WAITING,
            "scheduled": self.FILTER_SCHEDULED,
            "completed": self.FILTER_COMPLETED,
        }
        self.click(mapping[name.lower()])
        # Wait for the inline loading spinner to disappear
        self.wait_for_element_to_disappear(
            (By.XPATH, "//span[contains(., 'Loading consultations')]"), timeout=30
        )

    def open_first_waiting_consultation_schedule(self) -> Modal:
        """Click the first consultation card that offers 'Schedule Meeting'."""
        self.click(self.SCHEDULE_MEETING_BUTTON)
        modal = Modal(self.driver, "Schedule Meeting", self.base_url)
        modal.wait_for_visible(modal.root, timeout=10)
        return modal

    # -- AI chat ---------------------------------------------------------------

    def open_ai_chat(self):
        from pages.ai_chat_page import AIChatPage
        self.click(self.AI_CHAT_BUTTON)
        chat = AIChatPage(self.driver, self.base_url)
        chat.wait_until_open()
        return chat

    def wait_for_element_to_disappear(self, locator: tuple, timeout: int = 15) -> None:
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        WebDriverWait(self.driver, timeout).until(
            EC.invisibility_of_element_located(locator)
        )
