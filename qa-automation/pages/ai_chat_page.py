"""
AIChatPage - the floating AI Assistant widget on the doctor dashboard.

The widget renders plain-text responses with optional "Sources:" and
"Tools Used:" sections. Messages are divs; assistant bubbles are the
non-user (left-aligned) ones.
"""

import time

from selenium.webdriver.common.by import By

from pages.base_page import BasePage


class AIChatPage(BasePage):
    HEADER = (By.XPATH, "//h2[contains(., 'AI Assistant')]")
    INPUT = (By.CSS_SELECTOR, "textarea[placeholder*='Ask me about']")
    SEND_BUTTON = (By.XPATH, "//button[normalize-space()='Send']")
    CLEAR_BUTTON = (By.XPATH, "//button[contains(., 'Clear Chat')]")
    MINIMIZE_BUTTON = (By.CSS_SELECTOR, "button[aria-label='Minimize chat']")
    CLOSE_BUTTON = (By.CSS_SELECTOR, "button[aria-label='Close chat']")

    # Assistant message bubbles: left-aligned (justify-start), contain time footer
    ASSISTANT_MESSAGES = (
        By.XPATH,
        "//div[contains(@class,'justify-start')]//div[contains(@class,'bg-gray-100')]",
    )
    LOADING_DOTS = (By.XPATH, "//div[contains(@class,'animate-bounce')]")

    def wait_until_open(self, timeout: int = 15) -> None:
        self.wait_for_visible(self.HEADER, timeout)

    def is_open(self) -> bool:
        return self.is_displayed(self.HEADER, timeout=3)

    def send_message(self, text: str, timeout: int = 120) -> str:
        """Type and send a message; return the assistant reply text."""
        before = self.assistant_message_count()
        self.type_text(self.INPUT, text)
        self.click(self.SEND_BUTTON)
        return self.wait_for_reply(before, timeout=timeout)

    def assistant_message_count(self) -> int:
        self.driver.implicitly_wait(1)
        try:
            return len(self.driver.find_elements(*self.ASSISTANT_MESSAGES))
        finally:
            self.driver.implicitly_wait(0)

    def wait_for_reply(self, previous_count: int, timeout: int = 120) -> str:
        """Poll until a new assistant message appears and loading stops."""
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.assistant_message_count() > previous_count and not self._is_loading():
                return self.last_assistant_message_text()
            time.sleep(1)
        raise TimeoutError("Timed out waiting for AI assistant reply")

    def _is_loading(self) -> bool:
        self.driver.implicitly_wait(1)
        try:
            return len(self.driver.find_elements(*self.LOADING_DOTS)) > 0
        finally:
            self.driver.implicitly_wait(0)

    def last_assistant_message_text(self) -> str:
        msgs = self.driver.find_elements(*self.ASSISTANT_MESSAGES)
        if not msgs:
            return ""
        return msgs[-1].text

    def last_assistant_sources(self) -> list[str]:
        """Extract 'Sources:' lines from the last assistant message."""
        msgs = self.driver.find_elements(*self.ASSISTANT_MESSAGES)
        if not msgs:
            return []
        text = msgs[-1].text
        sources = []
        in_sources = False
        for line in text.splitlines():
            if line.strip().startswith("Sources:"):
                in_sources = True
                continue
            if in_sources:
                stripped = line.strip()
                if not stripped:
                    in_sources = False
                    continue
                if stripped.startswith("Tools Used:"):
                    break
                sources.append(stripped)
        return sources

    def minimize(self) -> None:
        self.click(self.MINIMIZE_BUTTON)

    def is_minimized(self) -> bool:
        return not self.is_open()

    def restore(self) -> None:
        # The minimized state shows a floating 'AI Assistant' pill button
        self.click((By.XPATH, "//button[contains(., 'AI Assistant')]"))
        self.wait_until_open()

    def clear_chat(self) -> None:
        self.click(self.CLEAR_BUTTON)
