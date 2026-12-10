"""
BasePage - shared WebDriver helpers for all page objects.

Convention: explicit WebDriverWait everywhere; no implicit waits.
"""

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException

DEFAULT_TIMEOUT = 15


class BasePage:
    def __init__(self, driver: WebDriver, base_url: str = "", timeout: int = DEFAULT_TIMEOUT):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # -- navigation ---------------------------------------------------------

    def open(self, path: str = "") -> None:
        self.driver.get(f"{self.base_url}{path}")

    def current_url(self) -> str:
        return self.driver.current_url

    # -- explicit waits ------------------------------------------------------

    def wait(self, timeout: int | None = None) -> WebDriverWait:
        return WebDriverWait(self.driver, timeout or self.timeout)

    def wait_for_element(self, locator: tuple, timeout: int | None = None) -> WebElement:
        return self.wait(timeout).until(EC.presence_of_element_located(locator))

    def wait_for_visible(self, locator: tuple, timeout: int | None = None) -> WebElement:
        return self.wait(timeout).until(EC.visibility_of_element_located(locator))

    def wait_for_clickable(self, locator: tuple, timeout: int | None = None) -> WebElement:
        return self.wait(timeout).until(EC.element_to_be_clickable(locator))

    def wait_for_url_contains(self, fragment: str, timeout: int | None = None) -> None:
        self.wait(timeout).until(EC.url_contains(fragment))

    def wait_for_text_in_element(self, locator: tuple, text: str, timeout: int | None = None) -> bool:
        try:
            self.wait(timeout).until(EC.text_to_be_present_in_element(locator, text))
            return True
        except TimeoutException:
            return False

    # -- interactions ---------------------------------------------------------

    def click(self, locator: tuple, timeout: int | None = None) -> None:
        self.wait_for_clickable(locator, timeout).click()

    def type_text(self, locator: tuple, text: str, timeout: int | None = None) -> None:
        element = self.wait_for_visible(locator, timeout)
        element.clear()
        element.send_keys(text)

    def get_text(self, locator: tuple, timeout: int | None = None) -> str:
        return self.wait_for_visible(locator, timeout).text

    def is_displayed(self, locator: tuple, timeout: int = 5) -> bool:
        try:
            return self.wait_for_visible(locator, timeout).is_displayed()
        except TimeoutException:
            return False
