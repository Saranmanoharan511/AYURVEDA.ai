"""JSON reporting for doctor AI chat eval runs."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from evals.config import EvalSettings, REPORT_DIR
from evals.types import EvalCaseResult


def write_report(results: List[EvalCaseResult], settings: EvalSettings) -> Path:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    report_path = REPORT_DIR / f"ai_chat_eval_{settings.run_id}_{timestamp}.json"
    latest_path = REPORT_DIR / "latest.json"

    payload: Dict[str, Any] = {
        "run_id": settings.run_id,
        "generated_at": timestamp,
        "judge_model": settings.judge_model,
        "assert_judge": settings.assert_judge,
        "total": len(results),
        "passed": sum(1 for r in results if r.passed),
        "failed": sum(1 for r in results if not r.passed),
        "cases": [r.to_dict() for r in results],
    }

    for path in (report_path, latest_path):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, default=str)
    return report_path
