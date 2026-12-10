"""
DeepEval metric wrappers for the clinical AI assistant.

All wrappers degrade gracefully: if `deepeval` is not installed or no
model credentials are configured, `available()` returns False and the
tests skip instead of failing.
"""

import os
from typing import Optional


def eval_available() -> bool:
    try:
        import deepeval  # noqa: F401
    except ImportError:
        return False
    return bool(os.environ.get("EVAL_OPENAI_API_KEY") or os.environ.get("AWS_ACCESS_KEY_ID"))


def _model():
    """Build the judge model from env config."""
    model_name = os.environ.get("EVAL_MODEL", "gpt-4o-mini")

    if model_name.startswith("bedrock/") or os.environ.get("AWS_ACCESS_KEY_ID"):
        # DeepEval supports litellm-style model strings incl. bedrock/...
        from deepeval.models import ChatOpenAIModel  # type: ignore
        # ChatOpenAIModel wraps litellm; bedrock models route via AWS creds
        return ChatOpenAIModel(model=model_name)

    from deepeval.models import ChatOpenAIModel  # type: ignore
    return ChatOpenAIModel(model=model_name)


def answer_relevancy_metric():
    from deepeval.metrics import AnswerRelevancyMetric  # type: ignore
    return AnswerRelevancyMetric(model=_model())


def faithfulness_metric():
    from deepeval.metrics import FaithfulnessMetric  # type: ignore
    return FaithfulnessMetric(model=_model())


def hallucination_metric():
    from deepeval.metrics import HallucinationMetric  # type: ignore
    return HallucinationMetric(model=_model())


def clinical_grounding_metric():
    """
    Custom clinical check: the response must either cite a source
    (database/document) or explicitly state it lacks information.
    Returns (passed: bool, reason: str).
    """
    def check(actual_output: str, retrieval_context: Optional[list] = None) -> tuple[bool, str]:
        text = (actual_output or "").lower()
        cites = "source" in text or "sql results" in text or "document" in text
        admits_unknown = "don't have enough information" in text or "not found" in text
        if cites or admits_unknown:
            return True, "response cites evidence or admits missing data"
        return False, "response makes claims without citing sources or admitting missing data"

    return check
