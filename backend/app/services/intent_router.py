"""
Intent Router Service

Analyzes doctor's questions and selects appropriate tools.
This is the routing logic for the AI orchestrator.
"""

import re
import logging
from typing import List, Dict, Any, Optional
from app.schemas.ai import IntentRouterRequest, IntentRouterResponse, IntentClassification
from app.services.bedrock_service import BedrockService

# Configure logging
logger = logging.getLogger(__name__)


class IntentRouter:
    """
    Intent Router for analyzing user queries and selecting tools.

    This router uses LLM-based intent classification (Bedrock) to determine
    the intent of a user query and suggest appropriate tools to use.
    Falls back to pattern-based classification if LLM is unavailable.
    """

    # Keyword patterns used for secondary-intent detection and the
    # pattern-matching fallback classifier.
    INTENT_PATTERNS = {
        "sql_query": [
            r"how many", r"count", r"number of", r"total", r"list", r"show",
            r"patient", r"consultation", r"prescription", r"appointment", r"doctor", r"medicine",
            # Document/report existence & listing questions are answered from
            # the reports / patient_documents tables, not chunk content
            r"any documents?", r"any reports?",
            r"documents?\s+(attached|uploaded|available|on file|for|of|belonging)",
            r"reports?\s+(attached|uploaded|available|on file|for|of|belonging)",
            r"(attached|uploaded)\s+(documents?|reports?)",
            # Ayurvedic intake-form fields stored in consultations.intake_data
            r"pariksha", r"agni", r"ama\b", r"prakriti", r"vikriti", r"dosha",
            r"panchakarma", r"vitals?", r"nadi\b", r"ashtavidha", r"koshtha",
            r"srotas?", r"dhatu", r"intake"
        ],
        "rag_search": [
            r"document", r"report", r"file", r"upload", r"search.*document",
            r"what does.*say", r"mentioned", r"according to",
            r"diagnosis", r"diagnosed", r"diagnos",
            r"assessment", r"impression", r"findings?", r"clinical",
            r"previous\s+(diagnosis|report|result|finding|test)"
        ],
        "analytics": [
            r"analytics", r"statistics", r"metrics", r"trends", r"performance",
            r"most common", r"how often", r"rate"
        ],
        "patient_context": [
            r"tell me about", r"summary", r"overview", r"profile", r"context"
        ]
    }

    # Intents that may be added as secondary tool executions
    SECONDARY_INTENT_WHITELIST = {"sql_query", "rag_search", "analytics"}

    def __init__(self):
        self.bedrock_service = BedrockService()
    
    def route(self, request: IntentRouterRequest) -> IntentRouterResponse:
        """
        Analyze the user query and determine the intent.

        Args:
            request: IntentRouterRequest with user query and context

        Returns:
            IntentRouterResponse with classification and execution plan
        """
        logger.info(f"[INTENT ROUTER] === ROUTE START ===")
        logger.info(f"[INTENT ROUTER] User Query: {request.query}")
        logger.info(f"[INTENT ROUTER] Context: {request.context}")

        query = request.query.lower()

        # Determine primary intent
        primary_intent, confidence, secondary_intents = self._classify_intent(query)

        logger.info(f"[INTENT ROUTER] Primary Intent: {primary_intent}")
        logger.info(f"[INTENT ROUTER] Confidence: {confidence}")
        logger.info(f"[INTENT ROUTER] Secondary Intents: {secondary_intents}")

        # Build execution plan
        execution_plan = self._build_execution_plan(
            primary_intent,
            secondary_intents,
            request.context
        )

        logger.info(f"[INTENT ROUTER] Execution Plan: {execution_plan}")

        # Determine if patient context is needed
        requires_patient_context = self._needs_patient_context(query, request.context)
        logger.info(f"[INTENT ROUTER] Requires Patient Context: {requires_patient_context}")

        classification = IntentClassification(
            primary_intent=primary_intent,
            confidence=confidence,
            secondary_intents=secondary_intents,
            suggested_tools=execution_plan
        )

        logger.info(f"[INTENT ROUTER] === ROUTE COMPLETE ===")

        return IntentRouterResponse(
            classification=classification,
            execution_plan=execution_plan,
            requires_patient_context=requires_patient_context
        )
    
    def _classify_intent(self, query: str) -> tuple:
        """
        Classify the intent of the query using LLM.

        Args:
            query: Lowercase user query

        Returns:
            Tuple of (primary_intent, confidence, secondary_intents)
        """
        logger.info(f"[INTENT ROUTER] === LLM INTENT CLASSIFICATION START ===")

        # Try LLM-based classification first
        if self.bedrock_service.is_available():
            try:
                llm_intent = self._classify_intent_with_llm(query)

                # Guard against LLM misclassification: small models sometimes
                # pick a plausible-sounding but wrong intent. If the LLM's
                # choice has zero keyword support while another intent is
                # clearly supported, trust the pattern evidence instead.
                scores = self._score_intents(query)
                primary_intent = llm_intent
                if scores.get(llm_intent, 0) == 0 and scores:
                    pattern_winner = max(scores, key=scores.get)
                    if scores[pattern_winner] >= 2:
                        logger.info(
                            f"[INTENT ROUTER] LLM intent '{llm_intent}' has no "
                            f"pattern support; overriding with '{pattern_winner}'"
                        )
                        primary_intent = pattern_winner

                logger.info(f"[INTENT ROUTER] LLM classified intent as: {llm_intent} (effective: {primary_intent})")
                secondary = self._detect_secondary_intents(query, primary_intent)
                logger.info(f"[INTENT ROUTER] Secondary intents: {secondary}")
                logger.info(f"[INTENT ROUTER] === LLM INTENT CLASSIFICATION COMPLETE ===")
                return primary_intent, 0.9, secondary
            except Exception as e:
                logger.warning(f"[INTENT ROUTER] LLM classification failed: {str(e)}, falling back to pattern matching")
        else:
            logger.warning(f"[INTENT ROUTER] Bedrock not available, falling back to pattern matching")

        # Fallback to pattern-based classification
        primary_intent, confidence, _ = self._classify_intent_with_patterns(query)
        secondary = self._detect_secondary_intents(query, primary_intent)
        return primary_intent, confidence, secondary

    def _score_intents(self, query: str) -> Dict[str, int]:
        """Score each intent by counting matching keyword patterns."""
        scores = {}
        for intent, patterns in self.INTENT_PATTERNS.items():
            score = sum(1 for pattern in patterns if re.search(pattern, query))
            if score > 0:
                scores[intent] = score
        return scores

    def _detect_secondary_intents(self, query: str, primary_intent: str) -> List[str]:
        """
        Detect complementary intents so multi-source questions
        (e.g. 'show me patient X's reports and consultation count')
        trigger multiple tools.
        """
        scores = self._score_intents(query)
        candidates = [
            intent for intent, score in scores.items()
            if intent != primary_intent
            and intent in self.SECONDARY_INTENT_WHITELIST
            and score >= 2
        ]
        # Diagnosis/assessment findings live in BOTH structured intake_data
        # and uploaded report chunks - always run RAG as a secondary tool
        # for diagnosis-type questions even when keyword scoring is thin.
        if (
            'rag_search' not in candidates
            and primary_intent in ('sql_query', 'patient_context')
            and re.search(r'diagnos|assessment|impression|finding|pariksha|vikriti|agni|dosha|prakriti|koshtha|nadi|srotas|dhatu|\bama\b|follow.?up|review', query)
        ):
            candidates.append('rag_search')
        # Highest scoring first, cap at 2 secondary intents
        candidates.sort(key=lambda i: scores.get(i, 0), reverse=True)
        return candidates[:2]

    def _classify_intent_with_llm(self, query: str) -> str:
        """
        Classify intent using LLM (Bedrock).

        Args:
            query: User query

        Returns:
            Intent classification string
        """
        from app.schemas.ai import BedrockRequest

        logger.info(f"[INTENT ROUTER] Invoking Bedrock for intent classification")
        logger.info(f"[INTENT ROUTER] Query for classification: {query}")

        prompt = f"""
You are an intent classifier for a clinical assistant used by an Ayurveda doctor.
Classify the doctor's question into exactly ONE intent:

- sql_query: Questions answered from structured clinic records - patients, consultations, prescriptions, appointments, counts, lists, statuses, dates, "my patients", patient details by name or client ID, and whether documents/reports are attached or uploaded for a patient
- rag_search: Questions about the CONTENT of uploaded documents/reports - what a document says, findings written in reports, document text
- analytics: Aggregate statistics and trends - monthly counts, most common conditions, rates, distributions, performance over time
- patient_context: Request for a comprehensive overview/summary/profile of one specific patient
- general_question: General medical or Ayurveda knowledge NOT about clinic records

Examples:
- "How many patients do I have?" -> sql_query
- "Show me consultations for AYU-000001" -> sql_query
- "Are there any documents attached to this patient?" -> sql_query
- "What did the lab report say about vitamin D?" -> rag_search
- "What are the most common conditions this month?" -> analytics
- "Tell me about patient Saran" -> patient_context
- "What is the difference between Vata and Pitta?" -> general_question

Question: "{query}"

Return ONLY the intent name (one of: sql_query, rag_search, analytics, patient_context, general_question). Do not include any explanation.
"""

        bedrock_request = BedrockRequest(
            prompt=prompt,
            model_id=self.bedrock_service.model_id,
            max_tokens=50,
            temperature=0.1,
            system_prompt="You are an intent classifier. Return only the intent name."
        )

        try:
            response = self.bedrock_service.invoke_model(bedrock_request)
            intent = response.text.strip().lower()

            logger.info(f"[INTENT ROUTER] Bedrock raw response: {response.text}")
            logger.info(f"[INTENT ROUTER] Classified intent: {intent}")

            # Validate the returned intent
            valid_intents = ["sql_query", "rag_search", "analytics", "patient_context", "general_question"]
            if intent in valid_intents:
                return intent
            else:
                logger.warning(f"[INTENT ROUTER] LLM returned invalid intent: {intent}, defaulting to general_question")
                return "general_question"

        except Exception as e:
            logger.error(f"[INTENT ROUTER] LLM intent classification error: {str(e)}")
            raise

    def _classify_intent_with_patterns(self, query: str) -> tuple:
        """
        Fallback pattern-based intent classification.

        Args:
            query: Lowercase user query

        Returns:
            Tuple of (primary_intent, confidence, secondary_intents)
        """
        logger.info(f"[INTENT ROUTER] Using fallback pattern-based classification")

        # Simplified fallback patterns
        scores = self._score_intents(query)

        # Find the highest scoring intent
        if not scores:
            logger.info(f"[INTENT ROUTER] Pattern matching found no matches, defaulting to general_question")
            return "general_question", 0.5, []

        primary_intent = max(scores, key=scores.get)
        max_score = scores[primary_intent]

        # Calculate confidence
        total_patterns = sum(len(p) for p in self.INTENT_PATTERNS.values())
        confidence = min(max_score / max(total_patterns * 0.3, 1), 1.0)

        logger.info(f"[INTENT ROUTER] Pattern-based classification result: {primary_intent} (confidence: {confidence})")

        return primary_intent, confidence, []
    
    def _build_execution_plan(self, primary_intent: str, secondary_intents: List[str], context: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        Build an execution plan based on the intent classification.
        
        Args:
            primary_intent: Primary intent classification
            secondary_intents: Secondary intent classifications
            context: Additional context
            
        Returns:
            List of tool execution steps
        """
        plan = []
        
        # Only two tools exist: sql_tool (structured data) and rag_tool
        # (document content). Analytics and patient-overview questions are
        # answered through SQL; document questions can add RAG as a
        # complementary secondary tool.
        intent_tool_map = {
            "sql_query": {"tool": "sql_tool", "action": "execute_query"},
            "rag_search": {"tool": "rag_tool", "action": "retrieve"},
            "analytics": {"tool": "sql_tool", "action": "execute_query"},
            "patient_context": {"tool": "sql_tool", "action": "execute_query"},
        }

        # Build a flat plan: primary intent tool first, then complementary
        # secondary-intent tools (deduplicated by tool name)
        selected_intents = [primary_intent] + [
            i for i in secondary_intents if i != primary_intent
        ]

        seen_tools = set()
        priority = 1
        for intent in selected_intents:
            tool_spec = intent_tool_map.get(intent)
            if not tool_spec or tool_spec["tool"] in seen_tools:
                continue
            seen_tools.add(tool_spec["tool"])
            plan.append({**tool_spec, "intent": intent, "priority": priority})
            priority += 1

        # Fallback: no recognized intent -> no tools (general question path)
        return plan
    
    def _needs_patient_context(self, query: str, context: Dict[str, Any]) -> bool:
        """
        Determine if patient context is needed for the query.
        
        Args:
            query: User query
            context: Additional context
            
        Returns:
            Boolean indicating if patient context is needed
        """
        # Check if context already has patient information
        if context.get('patient_id') or context.get('client_id'):
            return False
        
        # Check if query mentions a specific patient
        patient_keywords = [
            r"patient\s+\w+",
            r"client\s+\w+",
            r"ayu-\d+",
            r"for\s+\w+\s+patient"
        ]
        
        for pattern in patient_keywords:
            if re.search(pattern, query, re.IGNORECASE):
                return True
        
        # Check if query is patient-specific
        patient_specific_patterns = [
            r"their",
            r"his",
            r"her",
            r"this patient",
            r"the patient"
        ]
        
        for pattern in patient_specific_patterns:
            if re.search(pattern, query, re.IGNORECASE):
                return True
        
        return False
    
    def extract_patient_candidates(self, query: str) -> List[str]:
        """
        Extract ordered patient-reference candidates from a query
        (client_id or name). Returns ALL plausible candidates - callers that
        need a trustworthy ref must verify candidates against the patients
        table (SQLTool.find_patient_by_name returns None on no/ambiguous
        match), because the capitalized-token fallback below can pick up
        non-name words like city or status values.

        Args:
            query: User query

        Returns:
            Ordered list of candidate reference strings (may be empty)
        """
        # Try to extract client ID (AYU-XXXXXX format)
        client_id_match = re.search(r"AYU-\d+", query, re.IGNORECASE)
        if client_id_match:
            return [client_id_match.group(0).upper()]

        # Try to extract patient name - several surface forms doctors use:
        # "patient Saran", "patient Saran Manoharan", "Saran's reports",
        # "for Saran", "about Hodor", "tell me about Saran Manoharan"
        name_patterns = [
            r"patient\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)",
            r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)['’]s\b",
            r"\b(?:for|about|of|regarding|re:?)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\b",
        ]
        stopwords = {
            'today', 'tomorrow', 'yesterday', 'patient', 'doctor', 'client',
            'this', 'that', 'these', 'those', 'what', 'when', 'where', 'which',
            'report', 'reports', 'document', 'documents', 'consultation',
            'consultations', 'appointment', 'appointments', 'prescription',
            'prescriptions', 'medicine', 'medicines', 'diagnosis', 'summary',
            'profile', 'overview', 'details', 'history', 'records', 'status',
            # common non-name capitalized words seen mid-query
            'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday',
            'sunday', 'january', 'february', 'march', 'april', 'may', 'june',
            'july', 'august', 'september', 'october', 'november', 'december',
            'morning', 'afternoon', 'evening', 'waiting', 'completed',
            'scheduled', 'pending', 'booked', 'meeting', 'intake', 'vitals',
            'zoom', 'india',
        }
        candidates: List[str] = []
        seen = set()

        def _add(candidate: str) -> None:
            key = candidate.lower()
            words = key.split()
            if key not in seen and not all(w in stopwords for w in words):
                seen.add(key)
                candidates.append(candidate.strip())

        for pattern in name_patterns:
            for name_match in re.finditer(pattern, query):
                _add(name_match.group(1))

        # Fallback: bare capitalized names anywhere in the query, e.g.
        # "How many appointments does Hodor have". Skips the sentence-initial
        # word, ALL-CAPS tokens (statuses like MORNING), and words with
        # underscores/digits. Candidates are DB-verified by the caller.
        for match in re.finditer(r"\b([A-Z][a-z]{2,}(?:\s+[A-Z][a-z]+)?)\b", query):
            if match.start() == 0:
                continue
            candidate = match.group(1)
            if '_' in candidate or candidate.isupper():
                continue
            _add(candidate)

        return candidates

    def extract_patient_reference(self, query: str) -> Optional[str]:
        """
        Extract the first patient reference (client_id or name) from a query.
        For trustworthy resolution use extract_patient_candidates and verify
        each candidate against the database.

        Args:
            query: User query

        Returns:
            Patient reference string or None
        """
        candidates = self.extract_patient_candidates(query)
        return candidates[0] if candidates else None
    
    def suggest_analytics_type(self, query: str) -> str:
        """
        Suggest the most appropriate analytics metric type.
        
        Args:
            query: User query
            
        Returns:
            Suggested metric type string
        """
        query_lower = query.lower()
        
        if "monthly" in query_lower or "consultation" in query_lower:
            return "monthly_consultations"
        
        if "common" in query_lower or "condition" in query_lower:
            return "common_conditions"
        
        if "trend" in query_lower or "treatment" in query_lower:
            return "treatment_trends"
        
        if "returning" in query_lower:
            return "returning_patients"
        
        if "city" in query_lower or "location" in query_lower:
            return "city_distribution"
        
        if "follow up" in query_lower:
            return "follow_up_counts"
        
        return "monthly_consultations"  # Default
