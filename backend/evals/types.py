"""Result types for doctor AI chat evals (no DeepEval dependency)."""

from dataclasses import dataclass, field, asdict
from typing import Any, Dict, List, Optional


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class EvalCaseResult:
    case_id: str
    category: str
    question: str
    passed: bool
    duration_ms: float
    checks: List[CheckResult] = field(default_factory=list)
    judge_metrics: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    response: str = ""
    sources: List[Dict[str, Any]] = field(default_factory=list)
    tool_executions: List[Dict[str, Any]] = field(default_factory=list)
    state_summary: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["checks"] = [c.to_dict() for c in self.checks]
        return data
