"""Configuration for the doctor AI chat eval suite.

All values are optional env vars so the suite can run manually against QA
without touching production config. The system under test still uses the
backend's normal DATABASE_URL / Bedrock settings.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


BASE_DIR = Path(__file__).resolve().parent


def _load_env_file() -> None:
    """Load eval-only settings from backend/evals/.env.

    App settings live in backend/.env and are loaded by pydantic-settings;
    keeping EVAL_* vars in a separate file avoids extra-field validation
    errors from the app Settings model.
    """
    path = BASE_DIR / ".env"
    try:
        if not path.exists():
            return
        for raw_line in path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value
    except OSError:
        return


_load_env_file()

DATASET_PATH = BASE_DIR / "datasets" / "doctor_ai_chat_golden.json"
REPORT_DIR = Path(os.getenv("EVAL_REPORT_DIR", str(BASE_DIR / "reports")))


@dataclass(frozen=True)
class EvalSettings:
    doctor_email: Optional[str] = (
        os.getenv("EVAL_DOCTOR_EMAIL") or os.getenv("DOCTOR_EMAIL") or None
    )
    doctor_id: Optional[str] = os.getenv("EVAL_DOCTOR_ID") or None

    openrouter_api_key: Optional[str] = (
        os.getenv("EVAL_OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY") or None
    )
    openrouter_base_url: str = os.getenv(
        "EVAL_OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"
    )
    judge_model: str = os.getenv("EVAL_JUDGE_MODEL", "openai/gpt-oss-20b")
    judge_temperature: float = float(os.getenv("EVAL_JUDGE_TEMPERATURE", "0"))

    run_id: str = os.getenv("EVAL_RUN_ID", "manual")
    assert_judge: bool = os.getenv("EVAL_ASSERT_JUDGE", "false").lower() == "true"

    faithfulness_threshold: float = float(os.getenv("EVAL_FAITHFULNESS_THRESHOLD", "0.7"))
    relevancy_threshold: float = float(os.getenv("EVAL_RELEVANCY_THRESHOLD", "0.7"))
    geval_threshold: float = float(os.getenv("EVAL_GEVAL_THRESHOLD", "0.7"))
    max_latency_ms: float = float(os.getenv("EVAL_MAX_LATENCY_MS", "0"))  # 0 = disabled
