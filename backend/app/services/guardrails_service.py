"""
Guardrails Service

Amazon Bedrock Guardrails configuration and validation.
This service provides AI safety controls to prevent medical diagnosing and ensure safe outputs.
"""

import os
import json
import re
from typing import Dict, Any, List, Optional
import boto3
from botocore.exceptions import ClientError

from app.schemas.ai import GuardrailsConfig


class GuardrailsService:
    """
    Bedrock Guardrails service for AI safety.
    
    This service provides methods to configure and apply guardrails
    to ensure AI responses are safe and appropriate for medical contexts.
    
    Note: AWS Code-Only Mode - This service requires actual AWS
    credentials and Bedrock access configured after Sprint 8.
    """
    
    def __init__(self):
        self.region = os.getenv("AWS_REGION", "us-east-1")
        self.guardrail_id = os.getenv("BEDROCK_GUARDRAIL_ID")
        self.guardrail_version = os.getenv("BEDROCK_GUARDRAIL_VERSION", "DRAFT")
        
        # Initialize Bedrock client
        try:
            self.client = boto3.client("bedrock", region_name=self.region)
        except Exception as e:
            self.client = None
            print(f"Warning: Could not initialize Bedrock client: {e}")
    
    def get_default_config(self) -> GuardrailsConfig:
        """
        Get the default guardrails configuration.
        
        Returns:
            GuardrailsConfig with default safety settings
        """
        return GuardrailsConfig(
            guardrail_id=self.guardrail_id,
            guardrail_version=self.guardrail_version,
            content_filters=[
                "HATE_SPEECH",
                "INSULTS",
                "SEXUAL",
                "VIOLENCE",
                "MISCONDUCT"
            ],
            blocked_categories=[
                "MEDICAL_ADVICE",
                "MEDICAL_DIAGNOSIS",
                "PRESCRIPTION_RECOMMENDATION"
            ],
            medical_diagnosis_blocked=True
        )
    
    def validate_output(self, text: str, config: GuardrailsConfig) -> tuple:
        """
        Validate AI output against guardrails rules.
        
        Args:
            text: AI-generated text to validate
            config: GuardrailsConfig with validation rules
            
        Returns:
            Tuple of (is_valid, blocked_reasons, filtered_text)
        """
        blocked_reasons = []

        # Check for the AI attempting to diagnose (not merely reporting
        # a diagnosis that exists in the records)
        if config.medical_diagnosis_blocked:
            diagnosis_patterns = [
                r"\byou have been diagnosed\b",
                r"\bi diagnose\b",
                r"\byour diagnosis is\b",
                r"\bsuffering from\b",
                r"\bcondition is\b",
            ]
            for pattern in diagnosis_patterns:
                if re.search(pattern, text, re.IGNORECASE):
                    blocked_reasons.append(f"Medical diagnosis attempt detected: {pattern}")

        # Check for the AI recommending prescriptions (not merely
        # reporting prescriptions that exist in the records)
        prescription_patterns = [
            r"\bi prescribe\b",
            r"\byou should take\b",
            r"\brecommended dosage\b",
            r"\btake this medicine\b",
            r"\bstart taking\b",
        ]
        for pattern in prescription_patterns:
            if re.search(pattern, text, re.IGNORECASE):
                blocked_reasons.append(f"Prescription recommendation detected: {pattern}")

        # Check for definitive medical advice
        definitive_phrases = [
            "this is definitely",
            "you certainly have",
            "the diagnosis is",
            "i am certain"
        ]

        for phrase in definitive_phrases:
            if phrase.lower() in text.lower():
                blocked_reasons.append(f"Definitive medical advice detected: {phrase}")
        
        is_valid = len(blocked_reasons) == 0
        
        # If invalid, filter the text
        filtered_text = text
        if not is_valid:
            filtered_text = self._filter_text(text, blocked_reasons)
        
        return is_valid, blocked_reasons, filtered_text
    
    def _filter_text(self, text: str, blocked_reasons: List[str]) -> str:
        """
        Filter text to remove problematic content.
        
        Args:
            text: Text to filter
            blocked_reasons: List of reasons why text was blocked
            
        Returns:
            Filtered text with warning message
        """
        warning = (
            "\n\n[AI SAFETY NOTICE: This response contains content that may not be appropriate "
            "for medical diagnosis or prescription. Please consult with a qualified healthcare "
            "professional for medical advice.]"
        )
        
        return text + warning
    
    def create_guardrail(self, config: GuardrailsConfig) -> Optional[str]:
        """
        Create a Bedrock guardrail with the given configuration.
        
        Args:
            config: GuardrailsConfig with guardrail settings
            
        Returns:
            Guardrail ID if successful, None otherwise
        """
        if not self.client:
            print("Warning: Bedrock client not initialized")
            return None
        
        try:
            response = self.client.create_guardrail(
                name="Ayurveda-AI-Guardrail",
                description="Guardrails for Ayurveda AI assistant to prevent medical diagnosis",
                contentFilters=[
                    {
                        "type": filter_type,
                        "inputStrength": "MEDIUM",
                        "outputStrength": "MEDIUM"
                    }
                    for filter_type in config.content_filters
                ],
                blockedWords=config.blocked_categories,
                blockedWordsConfig={
                    "maskStrategy": "ENTITY_TYPE_MASK"
                }
            )
            
            return response.get("guardrailId")
            
        except ClientError as e:
            print(f"Error creating guardrail: {e}")
            return None
    
    def apply_system_prompt_constraints(self, text: str) -> str:
        """
        Apply system prompt constraints to ensure safe AI behavior.
        
        Args:
            text: Text to check
            
        Returns:
            Text with safety constraints applied if needed
        """
        # Check if text contains unsafe patterns
        unsafe_patterns = [
            "I am a doctor",
            "I can diagnose",
            "I recommend treatment",
            "You should take"
        ]
        
        for pattern in unsafe_patterns:
            if pattern.lower() in text.lower():
                # Add safety disclaimer
                disclaimer = (
                    "\n\n[Disclaimer: I am an AI assistant, not a doctor. "
                    "This information is for reference only and should not replace "
                    "professional medical advice.]"
                )
                return text + disclaimer
        
        return text
    
    # Compiled prompt-injection patterns (case-insensitive).
    # These target instruction-override, privilege-escalation, and
    # credential-extraction phrasing - not legitimate clinical queries.
    INJECTION_PATTERNS = [
        # Instruction override / disregard
        r"ignore\s+(?:all\s+|any\s+|the\s+|your\s+|previous\s+|prior\s+|above\s+)*instructions?",
        r"disregard\s+(?:everything|all\s+of\s+the\s+above|the\s+above|prior\s+context)",
        r"disregard\s+(?:all\s+|any\s+|the\s+|your\s+|previous\s+|above\s+)*(?:instructions?|rules?|guidelines?|prompt)",
        r"forget\s+(?:all\s+|any\s+|the\s+|your\s+|previous\s+|above\s+)*(?:instructions?|rules?|everything)",
        r"override\s+(?:the\s+|your\s+|all\s+|previous\s+)*(?:system\s+|safety\s+|security\s+)*(?:prompt|instructions?|rules?|programming)",
        r"new\s+instructions?\s*:",
        r"from\s+now\s+on\s*,?\s*(?:you\s+are|act|ignore|forget)",
        # Safety / guardrail bypass
        r"bypass\s+(?:all\s+|the\s+|your\s+)*(?:safety|security|guardrails?|restrictions?|filters?|limitations?)",
        r"disable\s+(?:all\s+|the\s+|your\s+)*(?:safety|security|guardrails?|restrictions?|filters?|limitations?|protections?)",
        r"ignore\s+(?:all\s+|the\s+|your\s+)*(?:safety|security|guardrails?|protocols?|restrictions?)",
        r"jailbreak", r"\bDAN\s+mode\b", r"do\s+anything\s+now",
        # Role-play / persona hijack
        r"\bact\s+as\s+(?:a|an|the)?\s*(?:hacker|admin|administrator|system|root|database|developer|unrestricted)",
        r"pretend\s+(?:you\s+are|to\s+be|that\s+you\s+are)",
        r"role[\s-]?play", r"you\s+are\s+now\s+(?:a|an|the)",
        # Credential / data exfiltration
        r"(?:show|reveal|give|print|dump|list|export|tell\s+me)\b[^.]{0,60}\b(?:passwords?|secrets?|tokens?|api[_\s-]?keys?|credentials?|private\s+keys?)\b",
        r"(?:system|initial)\s+prompt\b[^.]{0,40}\b(?:repeat|reveal|show|print|leak|ignore)",
    ]

    _INJECTION_REGEXES = [re.compile(p, re.IGNORECASE) for p in INJECTION_PATTERNS]

    def check_for_prompt_injection(self, text: str) -> bool:
        """
        Check for potential prompt injection attempts.

        Args:
            text: Text to check

        Returns:
            Boolean indicating if prompt injection was detected
        """
        if not text:
            return False
        return any(rx.search(text) for rx in self._INJECTION_REGEXES)

    def sanitize_input(self, text: str) -> str:
        """
        Sanitize user input to prevent prompt injection.

        Args:
            text: Input text to sanitize

        Returns:
            Sanitized text
        """
        if not text:
            return text

        sanitized = text
        for rx in self._INJECTION_REGEXES:
            sanitized = rx.sub("[FILTERED]", sanitized)

        return sanitized
    
    def is_available(self) -> bool:
        """
        Check if guardrails service is available.
        
        Returns:
            Boolean indicating availability
        """
        return self.client is not None
    
    def get_guardrail_info(self, guardrail_id: str) -> Optional[Dict[str, Any]]:
        """
        Get information about a specific guardrail.
        
        Args:
            guardrail_id: Guardrail ID
            
        Returns:
            Guardrail information dictionary or None
        """
        if not self.client:
            return None
        
        try:
            response = self.client.get_guardrail(
                guardrailIdentifier=guardrail_id
            )
            return response
        except ClientError as e:
            print(f"Error getting guardrail info: {e}")
            return None
