"""
Grounding Validation Service (Guardrails AI)

Validates that the synthesized AI response is grounded in the retrieved
evidence (SQL results + document chunks) using the Guardrails AI
framework's Validator API.

This is the provenance/grounding equivalent of the Guardrails Hub
Provenance validators, adapted to this project's AWS Bedrock stack:
the stock provenance packages require sentence-transformers/torch,
which this project intentionally avoids (EMBEDDING_PROVIDER=bedrock).
Instead, claim verification is performed by the same Bedrock model
used for synthesis.
"""

import json
import logging
from typing import Any, Dict, List, Optional

from guardrails.validator_base import Validator, register_validator
from guardrails_ai.types.validation_result import Outcome, ValidationResult

from app.core.config import settings
from app.services.bedrock_service import BedrockService

logger = logging.getLogger(__name__)

# Cap on total source text sent to the verification model
MAX_SOURCE_CHARS = 12000
MAX_CLAIMS_TO_REPORT = 5


@register_validator(name="ayurveda/bedrock_provenance", data_type="string")
class BedrockProvenanceValidator(Validator):
    """
    Guardrails AI validator that checks response claims against source
evidence using Amazon Bedrock.

    Expects metadata["sources"] to be a list of evidence strings
    (serialized SQL results and/or document chunk text).
    """

    required_metadata_keys = ["sources"]

    def __init__(self, **kwargs):
        super().__init__(on_fail=kwargs.pop("on_fail", None), **kwargs)
        self._bedrock = BedrockService()

    def validate(self, value: Any, metadata: Dict[str, Any]) -> ValidationResult:
        response_text = str(value or "")
        sources = metadata.get("sources") or []

        # Nothing to verify against - upstream don't-know path handles
        # empty-evidence cases, so treat as pass here.
        if not response_text.strip() or not sources:
            return ValidationResult(outcome=Outcome.PASS, validated_chunk=value)

        if not self._bedrock.is_available():
            logger.warning("[GROUNDING] Bedrock unavailable - skipping provenance check")
            return ValidationResult(outcome=Outcome.PASS, validated_chunk=value)

        unsupported = self._find_unsupported_claims(response_text, sources)
        if unsupported is None:
            # Verification call itself failed - fail open to avoid breaking chat
            return ValidationResult(outcome=Outcome.PASS, validated_chunk=value)

        if not unsupported:
            return ValidationResult(outcome=Outcome.PASS, validated_chunk=value)

        return ValidationResult(
            outcome=Outcome.FAIL,
            metadata={"unsupported_claims": unsupported},
            validated_chunk=value,
        )

    def _find_unsupported_claims(
        self, response_text: str, sources: List[str]
    ) -> Optional[List[str]]:
        """
        Ask Bedrock which claims in the response are not supported by the
        sources. Returns a list of unsupported claims, an empty list when
        everything is grounded, or None when the check could not run.
        """
        from app.schemas.ai import BedrockRequest

        sources_block = "\n\n".join(
            f"[SOURCE {i + 1}]\n{s[:2000]}" for i, s in enumerate(sources)
        )[:MAX_SOURCE_CHARS]

        prompt = f"""You are a fact-checking assistant. Determine whether every factual claim in the RESPONSE is supported by the SOURCES.

RULES:
- A claim is supported if the sources contain the information it states (exact wording is not required).
- Formatting, headings, and the "Source:" attribution lines are not claims - ignore them.
- General disclaimers and statements about missing information are not claims.
- The exact phrase "I don't have enough information" and any statement that data is unavailable, missing, or not found is NEVER a claim.
- If every factual claim is supported, reply with exactly: ALL_SUPPORTED
- Otherwise reply with one line per unsupported claim in this format:
  UNSUPPORTED: <the claim>

SOURCES:
{sources_block}

RESPONSE:
{response_text[:6000]}
"""

        try:
            bedrock_request = BedrockRequest(
                prompt=prompt,
                model_id=self._bedrock.model_id,
                max_tokens=400,
                temperature=0.0,
                system_prompt=(
                    "You are a strict fact-checker. Output only ALL_SUPPORTED "
                    "or UNSUPPORTED: lines. No explanations."
                ),
            )
            result = self._bedrock.invoke_model(bedrock_request)
            text = (result.text or "").strip()
        except Exception as e:
            logger.warning(f"[GROUNDING] Provenance check call failed: {e}")
            return None

        if text.upper().startswith("ALL_SUPPORTED"):
            return []

        claims = [
            line.split(":", 1)[1].strip()
            for line in text.splitlines()
            if line.strip().upper().startswith("UNSUPPORTED:")
        ]
        logger.info(
            f"[GROUNDING] Found {len(claims)} unsupported claim(s): {claims[:MAX_CLAIMS_TO_REPORT]}"
        )
        return claims[:MAX_CLAIMS_TO_REPORT]


class GroundingService:
    """
    Wrapper around the Guardrails AI provenance validator.

    Collects evidence sources from orchestrator tool results and checks
    the final response for unsupported claims. Fails open: any error
    leaves the response untouched so chat never breaks.
    """

    def __init__(self):
        self.validator = BedrockProvenanceValidator()

    def is_enabled(self) -> bool:
        return bool(settings.GROUNDING_VALIDATION_ENABLED)

    def validate_response(
        self, response_text: str, sources: List[str]
    ) -> Dict[str, Any]:
        """
        Validate a response against evidence sources.

        Returns:
            {"checked": bool, "grounded": bool, "unsupported_claims": list}
        """
        if not self.is_enabled():
            return {"checked": False, "grounded": True, "unsupported_claims": []}

        try:
            result = self.validator.validate(
                response_text, {"sources": sources}
            )
            unsupported = (result.metadata or {}).get("unsupported_claims", [])
            grounded = result.outcome == Outcome.PASS
            return {
                "checked": True,
                "grounded": grounded,
                "unsupported_claims": unsupported,
            }
        except Exception as e:
            logger.warning(f"[GROUNDING] Validation error, failing open: {e}")
            return {"checked": False, "grounded": True, "unsupported_claims": []}
