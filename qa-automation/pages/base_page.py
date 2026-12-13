from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait


class BasePage:
    def __init__(self, driver, base_url: str):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.wait = WebDriverWait(driver, 15)

    def open(self, path: str = ""):
        self.driver.get(f"{self.base_url}/{path.lstrip('/')}")

    def find_visible(self, by, value):
        return self.wait.until(EC.visibility_of_element_located((by, value)))

    def click(self, by, value):
        self.find_visible(by, value).click()

    def send_keys(self, by, value, text: str):
        element = self.find_visible(by, value)
        element.clear()
        element.send_keys(text)

    def get_text(self, by, value) -> str:
        return self.find_visible(by, value).text

    def wait_for_url_contains(self, text: str):
        self.wait.until(EC.url_contains(text))
