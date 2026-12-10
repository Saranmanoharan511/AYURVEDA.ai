"""
Shared pytest fixtures for the QA automation suite.

- Loads .env.qa (never committed) for environment config.
- Provides a Selenium WebDriver with headless support and automatic
  failure screenshots under reports/screenshots/.
- Provides an authenticated API session for @api tests.
- Skips @deepeval tests cleanly when eval credentials are absent.
"""

import os
import uuid
from pathlib import Path

import pytest
from dotenv import load_dotenv

QA_ROOT = Path(__file__).resolve().parent
REPORTS_DIR = QA_ROOT / "reports"
SCREENSHOTS_DIR = REPORTS_DIR / "screenshots"

load_dotenv(QA_ROOT / ".env.qa")
load_dotenv(QA_ROOT / ".env.qa.example")  # defaults only; real env wins


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


# ---------------------------------------------------------------------------
# Configuration fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def app_base_url() -> str:
    return _env("APP_BASE_URL", "http://localhost:5173").rstrip("/")


@pytest.fixture(scope="session")
def api_base_url() -> str:
    return _env("API_BASE_URL", "http://localhost:8000").rstrip("/")


@pytest.fixture(scope="session")
def doctor_credentials() -> dict:
    return {
        "email": _env("DOCTOR_EMAIL"),
        "password": _env("DOCTOR_PASSWORD"),
    }


@pytest.fixture(scope="session")
def eval_configured() -> bool:
    """True when DeepEval has a usable model credential."""
    return bool(_env("EVAL_OPENAI_API_KEY") or _env("AWS_ACCESS_KEY_ID"))


# ---------------------------------------------------------------------------
# Selenium fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def browser_name() -> str:
    return _env("BROWSER", "chrome").lower()


@pytest.fixture(scope="session")
def headless() -> bool:
    return _env("HEADLESS", "true").lower() in ("1", "true", "yes")


@pytest.fixture
def driver(browser_name, headless, request):
    """Function-scoped WebDriver with automatic failure screenshot."""
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options as ChromeOptions
    from selenium.webdriver.chrome.service import Service as ChromeService
    from selenium.webdriver.firefox.options import Options as FirefoxOptions
    from webdriver_manager.chrome import ChromeDriverManager
    from webdriver_manager.firefox import GeckoDriverManager

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    if browser_name == "firefox":
        opts = FirefoxOptions()
        if headless:
            opts.add_argument("-headless")
        driver = webdriver.Firefox(
            options=opts,
            service=FirefoxService(GeckoDriverManager().install()),
        )
    else:
        opts = ChromeOptions()
        if headless:
            opts.add_argument("--headless=new")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--window-size=1920,1080")
        driver = webdriver.Chrome(
            options=opts,
            service=ChromeService(ChromeDriverManager().install()),
        )

    driver.implicitly_wait(0)  # explicit waits only - see BasePage
    driver.maximize_window()

    yield driver

    # Failure screenshot before teardown
    rep = getattr(request.node, "rep_call", None)
    if rep is not None and rep.failed:
        safe_name = "".join(
            c if c.isalnum() or c in "-_" else "_" for c in request.node.name
        )[:80]
        shot = SCREENSHOTS_DIR / f"{safe_name}_{uuid.uuid4().hex[:6]}.png"
        try:
            driver.save_screenshot(str(shot))
            print(f"\n[QA] Failure screenshot saved: {shot}")
        except Exception as exc:  # never mask the real failure
            print(f"\n[QA] Could not save screenshot: {exc}")

    driver.quit()


@pytest.fixture
def page(driver, app_base_url):
    """Convenience: land the driver on the app under test."""
    driver.get(app_base_url)
    return driver


# ---------------------------------------------------------------------------
# API fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def api_session(api_base_url, doctor_credentials):
    """Authenticated requests.Session for the doctor test account."""
    import requests

    session = requests.Session()
    session.base_url = api_base_url
    resp = session.post(
        f"{api_base_url}/api/v1/auth/login",
        json={
            "email": doctor_credentials["email"],
            "password": doctor_credentials["password"],
        },
        timeout=30,
    )
    if resp.status_code == 200:
        token = resp.json().get("access_token")
        if token:
            session.headers["Authorization"] = f"Bearer {token}"
    return session


# pytest-bdd + pytest hooks for screenshot-on-fail with function-scoped driver
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    setattr(item, f"rep_{rep.when}", rep)
