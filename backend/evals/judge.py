"""OpenRouter-backed LLM judge for DeepEval metrics.

The judge is only used to score answer quality. It is never the system under
test - production chat still runs through Bedrock.
"""

from typing import Optional

from evals.config import EvalSettings


def build_judge_model(settings: EvalSettings):
    """Return a DeepEval-compatible OpenAI model pointed at OpenRouter.

    Returns None when no API key is configured so deterministic/tool-level
    evals can still run without spending judge tokens.
    """
    if not settings.openrouter_api_key:
        return None

    from deepeval.models import OpenRouterModel  # imported lazily; eval-only dep

    return OpenRouterModel(
        model=settings.judge_model,
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        temperature=settings.judge_temperature,
    )
