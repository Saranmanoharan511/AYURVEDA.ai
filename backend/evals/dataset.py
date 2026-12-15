"""Dataset loading for doctor AI chat evals."""

import json
from pathlib import Path
from typing import Any, Dict, List

from evals.config import DATASET_PATH


def load_cases(path: Path = DATASET_PATH) -> List[Dict[str, Any]]:
    """Load and lightly validate the golden dataset."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)

    cases = data.get("cases", data if isinstance(data, list) else [])
    validated: List[Dict[str, Any]] = []
    for idx, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError(f"Eval case #{idx} is not an object")
        case = dict(case)
        case.setdefault("id", f"case_{idx}")
        if not case.get("question"):
            raise ValueError(f"Eval case {case['id']} missing 'question'")
        for list_key in (
            "expected_tools",
            "forbidden_tools",
            "expected_answer_contains",
            "forbidden_answer_contains",
            "expected_sql_contains",
            "forbidden_sql",
            "expected_sources",
            "expected_chunk_ids",
            "history",
        ):
            if list_key in case and case[list_key] is None:
                case[list_key] = []
        validated.append(case)
    return validated
