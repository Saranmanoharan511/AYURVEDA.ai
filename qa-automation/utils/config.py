import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    api_base_url: str = _env("QA_API_BASE_URL", _env("API_BASE_URL", "http://localhost:8000")).rstrip("/")
    frontend_url: str = _env("QA_FRONTEND_URL", _env("FRONTEND_URL", "http://localhost:5173")).rstrip("/")
    database_url: str = _env("QA_DATABASE_URL", _env("DATABASE_URL", ""))
    user_password: str = _env("QA_USER_PASSWORD", "")
    request_timeout: int = int(_env("QA_REQUEST_TIMEOUT", "30"))
    headless: bool = _env("QA_HEADLESS", "true").lower() == "true"
    cleanup_enabled: bool = _env("QA_CLEANUP_ENABLED", "true").lower() in ("1", "true", "yes")
    cleanup_retention_days: int = int(_env("QA_CLEANUP_RETENTION_DAYS", "7"))


settings = Settings()
