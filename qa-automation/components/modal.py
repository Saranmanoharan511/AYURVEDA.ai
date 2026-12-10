"""
Reusable modal component - the app uses fixed-overlay modals for
Schedule Meeting, Add Notes, Consultation Details, etc.
"""

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class Modal(BasePage):
    """Wraps a modal dialog identified by its heading text."""

    def __init__(self, driver: WebDriver, heading_text: str, base_url: str = ""):
        super().__init__(driver, base_url)
        self.heading_text = heading_text
        # Modal root: the white card inside the fixed overlay
        self.root = (By.XPATH, f"//h2[contains(text(), '{heading_text}')]/ancestor::div[contains(@class,'bg-white')][1]")

    def is_open(self) -> bool:
        return self.is_displayed(self.root)

    def close(self) -> None:
        # Prefer an explicit Cancel/Close button inside the modal
        for label in ("Cancel", "Close"):
            btn = (By.XPATH, f"{self._root_xpath()}//button[contains(., '{label}')]")
            if self.is_displayed(btn, timeout=2):
                self.click(btn)
                return
        # Fall back to the X icon button (svg inside a button)
        x_btn = (By.XPATH, f"{self._root_xpath()}//button[.//svg]")
        if self.is_displayed(x_btn, timeout=2):
            self.click(x_btn)

    def _root_xpath(self) -> str:
        return "//h2[contains(text(), '%s')]/ancestor::div[contains(@class,'bg-white')][1]" % self.heading_text

    def fill_field(self, label_text: str, value: str) -> None:
        field = (
            By.XPATH,
            f"{self._root_xpath()}//label[contains(., '{label_text}')]/following::input[1] | "
            f"{self._root_xpath()}//label[contains(., '{label_text}')]/following::textarea[1] | "
            f"{self._root_xpath()}//label[contains(., '{label_text}')]/following::select[1]",
        )
        # XPath union picks the first match in document order; ensure visible
        el = self.wait_for_visible(field)
        el.clear()
        el.send_keys(value)

    def click_button(self, label: str) -> None:
        self.click(
            (By.XPATH, f"{self._root_xpath()}//button[contains(., '{label}')]"),
            timeout=10,
        )
