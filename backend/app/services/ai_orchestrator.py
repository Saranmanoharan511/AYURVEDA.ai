"""
AI Orchestrator Service

LangGraph-style orchestration for multi-step AI tool execution.
This service coordinates the AI tools and Bedrock to answer doctor questions.
"""

import time
import json
import re
import logging
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session

from app.core.config import settings

from app.schemas.ai import (
    OrchestrationRequest, OrchestrationResponse, OrchestratorState,
    ChatRequest, ChatResponse, ToolExecution
)

# Configure logging
logger = logging.getLogger(__name__)
from app.services.intent_router import IntentRouter
from app.services.sql_tool import SQLTool
from app.services.rag_tool import RAGTool
from app.services.bedrock_service import BedrockService
from app.services.guardrails_service import GuardrailsService
from app.core.tracing import traced_step


class AIOrchestrator:
    """
    AI Orchestrator for multi-step tool execution and LLM coordination.
    
    This orchestrator implements a graph-based workflow:
    1. Analyze user query with Intent Router
    2. Execute appropriate tools (SQL, RAG, Analytics, Patient Context)
    3. Aggregate evidence from tools
    4. Synthesize response with Bedrock
    5. Apply guardrails for safety
    6. Return grounded response to user
    """
    
    def __init__(self, db: Session):
        self.db = db
        
        # Initialize tools - two-tool pipeline: SQL (structured data) + RAG (documents)
        self.intent_router = IntentRouter()
        self.sql_tool = SQLTool(db)
        self.rag_tool = RAGTool(db)
        self.bedrock_service = BedrockService()
        self.guardrails_service = GuardrailsService()

        # Guardrails AI provenance/grounding validation (optional - the
        # package may be absent in minimal environments)
        try:
            from app.services.grounding_service import GroundingService
            self.grounding_service = GroundingService()
        except Exception as e:
            logger.warning(f"[AI ORCHESTRATOR] Grounding validation unavailable: {e}")
            self.grounding_service = None
    
    def orchestrate(self, request: OrchestrationRequest) -> OrchestrationResponse:
        """
        Orchestrate the complete AI workflow.
        
        Args:
            request: OrchestrationRequest with user query and context
            
        Returns:
            OrchestrationResponse with final answer and execution history
        """
        start_time = time.time()
        
        # Initialize orchestrator state
        state = OrchestratorState(
            user_query=request.query,
            patient_id=request.patient_id,
            consultation_id=request.consultation_id,
            context=request.context,
            conversation_history=[
                {"role": m.role, "content": m.content}
                for m in (request.history or [])
            ][-settings.AI_CHAT_HISTORY_TURNS * 2:],
            standalone_query=request.query
        )

        # Root span for the whole chat request - all step spans below
        # nest under it, producing one end-to-end LangSmith trace.
        with traced_step(
            "ai_chat_request",
            run_type="chain",
            inputs={
                "query": request.query,
                "patient_id": request.patient_id,
                "consultation_id": request.consultation_id,
            },
            metadata={
                "doctor_id": (
                    request.context.get('doctor_id')
                    if isinstance(request.context, dict) else None
                ),
            },
        ) as root_run:
            try:
                # Step 0: Input guardrail check + follow-up resolution
                with traced_step(
                    "input_guardrail_check",
                    run_type="tool",
                    inputs={"query": state.user_query},
                ) as step_run:
                    injection_detected = self.guardrails_service.check_for_prompt_injection(
                        state.user_query
                    )
                    state = self._prepare_query(state)
                    step_run.outputs = {
                        "injection_detected": injection_detected,
                        "sanitized_query": state.user_query,
                        "standalone_query": state.standalone_query,
                    }

                # Step 1: Intent routing
                with traced_step(
                    "intent_routing",
                    run_type="chain",
                    inputs={"query": state.standalone_query or state.user_query},
                ) as step_run:
                    state = self._route_intent(state)
                    classification = state.intent_classification
                    step_run.outputs = {
                        "primary_intent": classification.primary_intent if classification else None,
                        "confidence": classification.confidence if classification else None,
                        "secondary_intents": classification.secondary_intents if classification else [],
                    }

                # Step 2: Tool execution (SQL + RAG spans are emitted inside)
                with traced_step(
                    "tool_execution",
                    run_type="chain",
                    inputs={"query": state.standalone_query or state.user_query},
                ) as step_run:
                    state = self._execute_tools(state)
                    step_run.outputs = {
                        "tools_run": [t.tool_name for t in state.execution_history],
                        "all_succeeded": all(t.success for t in state.execution_history),
                    }

                # Step 3: Evidence aggregation
                with traced_step(
                    "evidence_aggregation",
                    run_type="chain",
                    inputs={"tools": list(state.tool_results.keys())},
                ) as step_run:
                    state = self._aggregate_evidence(state)
                    step_run.outputs = {
                        "evidence_chars": len(state.aggregated_evidence or ""),
                    }

                # Step 4: LLM synthesis
                with traced_step(
                    "llm_synthesis",
                    run_type="llm",
                    inputs={"query": state.user_query},
                    metadata={"model_id": self.bedrock_service.model_id},
                ) as step_run:
                    state = self._synthesize_response(state)
                    llm_meta = getattr(self, "_last_llm_meta", {}) or {}
                    step_run.outputs = {
                        "response": state.final_response,
                        "tokens_used": llm_meta.get("tokens_used"),
                        "model_id": llm_meta.get("model_id"),
                    }

                # Step 5: Output guardrails (safety + grounding)
                with traced_step(
                    "output_guardrail_check",
                    run_type="tool",
                    inputs={"response": state.final_response},
                ) as step_run:
                    state = self._apply_guardrails(state)
                    guard_meta = getattr(self, "_last_guardrail_meta", {}) or {}
                    step_run.outputs = {
                        "final_response": state.final_response,
                        **guard_meta,
                    }

                orchestration_time = (time.time() - start_time) * 1000

                # Extract sources from tool results
                sources = self._extract_sources(state)
                self._last_state = state

                root_run.outputs = {
                    "final_response": state.final_response,
                    "orchestration_time_ms": orchestration_time,
                }

                return OrchestrationResponse(
                    final_response=state.final_response,
                    tool_executions=state.execution_history,
                    sources=sources,
                    confidence=self._calculate_confidence(state),
                    orchestration_time_ms=orchestration_time
                )

            except Exception as e:
                orchestration_time = (time.time() - start_time) * 1000
                raise Exception(f"AI Orchestration failed: {str(e)}")
    
    # Anaphora / follow-up indicators used for conversation memory resolution
    FOLLOWUP_PATTERN = re.compile(
        r"\b(it|that|this|they|them|their|he|she|his|her|him|previous|above|"
        r"earlier|those|these|same|again|what about|how about|also|and then)\b",
        re.IGNORECASE
    )

    # Queries that ASK which patient/entity something belongs to must stay
    # unscoped - injecting a patient ref from history would guarantee 0 rows
    # (e.g. "which patient complained of knee pain" after discussing AYU-000001)
    IDENTITY_SEEKING_PATTERN = re.compile(
        r"\bwhich\s+(patient|person|client)\b|\bwho\s+(has|had|complained|"
        r"booked|scheduled|is|was|are|were)\b|\bfind\s+(the\s+)?patient\b",
        re.IGNORECASE,
    )

    def _prepare_query(self, state: OrchestratorState) -> OrchestratorState:
        """
        Step 0: Sanitize the user query and resolve follow-up references
        using conversation history, producing a standalone query that
        retrieval and routing can act on.
        """
        # Strip prompt-injection patterns before anything else touches the query
        state.user_query = self.guardrails_service.sanitize_input(state.user_query).strip()

        history = state.conversation_history or []
        query = state.user_query

        # A query is a follow-up when it uses anaphora, is very short, or
        # references a previously-discussed entity with a definite article
        # ("the report", "the document") while carrying no patient reference
        # of its own.
        has_own_ref = bool(self.intent_router.extract_patient_reference(query))
        definite_entity_ref = re.search(
            r"\bthe (reports?|documents?|files?|patients?|consultations?|"
            r"prescriptions?|medicines?|diagnos(?:is|es)|tests?|results?|"
            r"appointments?)\b",
            query,
            re.IGNORECASE,
        )
        is_followup = (
            not self.IDENTITY_SEEKING_PATTERN.search(query)
            and (
                bool(self.FOLLOWUP_PATTERN.search(query))
                or len(query.split()) <= 4
                or (not has_own_ref and definite_entity_ref is not None)
            )
        )
        if not history or not is_followup:
            state.standalone_query = query
            state.current_step = "query_prepared"
            return state

        # Find the most recent patient reference in history. User messages
        # are preferred, but assistant answers often repeat the client ID
        # or patient name, so scan those too as a fallback. Candidates are
        # verified against the patients table so non-name capitalized words
        # (cities, statuses) are never injected into the standalone query.
        patient_ref = None
        last_user_query = None
        verifications = 0
        for msg in reversed(history):
            content = msg.get("content", "")
            if msg.get("role") == "user" and last_user_query is None:
                last_user_query = content
            if patient_ref is None:
                for cand in self.intent_router.extract_patient_candidates(content):
                    if verifications >= 12:
                        break
                    verifications += 1
                    if self._resolve_patient_reference(cand):
                        patient_ref = cand
                        break
            if patient_ref and last_user_query:
                break

        if patient_ref and patient_ref.upper() not in query.upper():
            # Carry the patient entity into the standalone query so SQL/RAG
            # generation and intent routing see the full context
            state.standalone_query = f"{query} (patient: {patient_ref})"
        elif last_user_query:
            state.standalone_query = f"{query} [follow-up to: {last_user_query[:200]}]"
        else:
            state.standalone_query = query

        logger.info(f"[AI ORCHESTRATOR] Standalone query resolved: {state.standalone_query}")
        state.current_step = "query_prepared"
        return state


    def _resolve_patient_reference(self, ref: str) -> Optional[Dict[str, Any]]:
        """Resolve a client_id or patient name to a patient record."""
        if not ref:
            return None
        patient_info = self.sql_tool.get_patient_by_client_id(ref)
        if not patient_info:
            patient_info = self.sql_tool.find_patient_by_name(ref)
        return patient_info


    def _route_intent(self, state: OrchestratorState) -> OrchestratorState:
        """
        Route the user query to determine intent.

        Args:
            state: Current orchestrator state

        Returns:
            Updated state with intent classification
        """
        from app.schemas.ai import IntentRouterRequest

        router_request = IntentRouterRequest(
            query=state.standalone_query or state.user_query,
            context=state.context
        )
        
        router_response = self.intent_router.route(router_request)
        state.intent_classification = router_response.classification
        state.current_step = "intent_routed"
        
        return state
    
    def _execute_tools(self, state: OrchestratorState) -> OrchestratorState:
        """
        Execute tools based on intent classification.
        
        Args:
            state: Current orchestrator state
            
        Returns:
            Updated state with tool results
        """
        tool_executions = []
        
        # Resolve patient reference if needed (check standalone query too).
        # Every extracted candidate is verified against the patients table -
        # client_id match first, then unique full_name match - so bare names
        # like "Hodor" scope correctly while non-name words are ignored.
        effective_query = state.standalone_query or state.user_query
        candidate_queries = [effective_query]
        if state.user_query != effective_query:
            candidate_queries.append(state.user_query)
        for candidate_query in candidate_queries:
            if state.patient_id:
                break
            for cand in self.intent_router.extract_patient_candidates(candidate_query):
                patient_info = self._resolve_patient_reference(cand)
                if patient_info:
                    state.patient_id = patient_info['patient_id']
                    break
        
        # Execute tools based on execution plan
        for step in state.intent_classification.suggested_tools:
            tool_name = step.get('tool')
            action = step.get('action')
            
            try:
                tool_start = time.time()
                
                if tool_name == "multi_tool":
                    # Execute multi-tool orchestration
                    result = self._execute_multi_tool(state, step.get('sub_steps', []))
                    state.tool_results['multi_tool'] = result
                elif tool_name == "sql_tool":
                    result = self._execute_sql_tool(state)
                    state.tool_results['sql'] = result
                elif tool_name == "rag_tool":
                    result = self._execute_rag_tool(state)
                    state.tool_results['rag'] = result
                else:
                    # Unknown tool, skip
                    result = {"error": f"Unknown tool: {tool_name}"}
                    state.tool_results[tool_name] = result
                
                tool_time = (time.time() - tool_start) * 1000
                
                tool_executions.append(ToolExecution(
                    tool_name=tool_name,
                    input_data=step,
                    output_data=result if isinstance(result, dict) else {"result": str(result)},
                    execution_time_ms=tool_time,
                    success=True
                ))
                
            except Exception as e:
                tool_executions.append(ToolExecution(
                    tool_name=tool_name,
                    input_data=step,
                    output_data=None,
                    execution_time_ms=0,
                    success=False,
                    error_message=str(e)
                ))
        
        state.execution_history = tool_executions
        state.current_step = "tools_executed"
        
        return state
    
    def _execute_sql_tool(self, state: OrchestratorState) -> Dict[str, Any]:
        """Execute SQL tool - always LLM-generated text-to-SQL."""
        from app.schemas.ai import SQLToolRequest

        # Pass the standalone query so follow-up references resolve to the
        # correct patient/context
        user_query = state.standalone_query or state.user_query
        filters = {'user_query': user_query}

        request = SQLToolRequest(
            patient_id=state.patient_id,
            doctor_id=state.context.get('doctor_id'),
            filters=filters
        )

        with traced_step(
            "sql_tool_execution",
            run_type="tool",
            inputs={
                "user_query": user_query,
                "patient_id": state.patient_id,
                "doctor_id": state.context.get('doctor_id'),
            },
        ) as step_run:
            response = self.sql_tool.execute_query(request)
            step_run.outputs = {
                "executed_sql": response.executed_sql,
                "row_count": response.row_count,
                "results": response.results[:50],
                "execution_time_ms": response.execution_time_ms,
            }

        return {
            "results": response.results,
            "row_count": response.row_count,
            "execution_time_ms": response.execution_time_ms,
            "executed_sql": response.executed_sql
        }
    
    # Matches the annotations _prepare_query appends to standalone_query
    _QUERY_ANNOTATION_PATTERN = re.compile(
        r"\s*\(patient:[^)]*\)|\s*\[follow-up to:[^\]]*\]",
        re.IGNORECASE
    )

    def _clean_retrieval_query(self, query: str) -> str:
        """Remove memory annotations so they don't pollute embeddings/tsquery."""
        return self._QUERY_ANNOTATION_PATTERN.sub("", query).strip()

    def _execute_rag_tool(self, state: OrchestratorState) -> Dict[str, Any]:
        """Execute hybrid RAG retrieval (vector + keyword + rerank)."""
        query = self._clean_retrieval_query(
            state.standalone_query or state.user_query
        )
        doctor_id = state.context.get('doctor_id') if isinstance(state.context, dict) else None

        with traced_step(
            "rag_document_retrieval",
            run_type="retriever",
            inputs={
                "query": query,
                "patient_id": state.patient_id,
                "doctor_id": doctor_id,
            },
        ) as step_run:
            response = self.rag_tool.retrieve_hybrid(
                query=query,
                patient_id=state.patient_id,
                doctor_id=doctor_id,
                consultation_id=state.consultation_id,
                top_k=8
            )
            step_run.outputs = {
                "chunk_count": response.chunk_count,
                "chunks": [
                    {
                        "source_filename": c.get("source_filename") if isinstance(c, dict) else getattr(c, "source_filename", None),
                        "document_type": c.get("document_type") if isinstance(c, dict) else getattr(c, "document_type", None),
                        "similarity": c.get("similarity") if isinstance(c, dict) else getattr(c, "similarity", None),
                    }
                    for c in (response.chunks or [])[:8]
                ],
            }

        return {
            "query": response.query,
            "chunks": response.chunks,
            "chunk_count": response.chunk_count
        }
    
    def _execute_multi_tool(self, state: OrchestratorState, sub_steps: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Execute multiple tools in sequence for multi-tool orchestration.
        
        Args:
            state: Current orchestrator state
            sub_steps: List of tool execution steps
            
        Returns:
            Dict with combined results from all sub-tools
        """
        results = {}
        
        for sub_step in sub_steps:
            tool_name = sub_step.get('tool')
            action = sub_step.get('action')
            
            try:
                if tool_name == "sql_tool":
                    result = self._execute_sql_tool(state)
                    results['sql'] = result
                elif tool_name == "rag_tool":
                    result = self._execute_rag_tool(state)
                    results['rag'] = result
            except Exception as e:
                results[f'{tool_name}_error'] = str(e)
        
        return results
    
    def _aggregate_evidence(self, state: OrchestratorState) -> OrchestratorState:
        """
        Aggregate evidence from tool results.
        
        Args:
            state: Current orchestrator state
            
        Returns:
            Updated state with aggregated evidence
        """
        evidence_parts = []

        # Merge multi_tool results into main tool_results for aggregation
        if 'multi_tool' in state.tool_results and isinstance(state.tool_results['multi_tool'], dict):
            multi_tool_results = state.tool_results['multi_tool']
            for tool_name, tool_result in multi_tool_results.items():
                # Only merge if not already present in main results
                if tool_name not in state.tool_results:
                    state.tool_results[tool_name] = tool_result

        # Format SQL results - authoritative structured data
        if 'sql' in state.tool_results:
            sql_result = state.tool_results['sql']
            results = sql_result.get('results', [])
            if results:
                evidence_parts.append(
                    "DATABASE QUERY RESULTS (authoritative - report exactly these values, do not alter them):\n"
                    + json.dumps(results[:50], indent=2, default=str)
                )
            else:
                evidence_parts.append(
                    "DATABASE QUERY RESULTS: The query executed successfully but returned 0 rows. "
                    "No matching records exist in the database."
                )

        # Format RAG results - reranked document evidence
        if 'rag' in state.tool_results:
            rag_result = state.tool_results['rag']
            chunks = rag_result.get('chunks', [])
            if chunks:
                lines = ["RETRIEVED DOCUMENT EXCERPTS (ranked by relevance):"]
                for i, chunk in enumerate(chunks[:8], 1):
                    score = chunk.get('similarity')
                    score_str = f" (relevance: {score:.2f})" if isinstance(score, (int, float)) else ""
                    lines.append(
                        f"\n[{i}] Source: {chunk.get('source_filename', 'unknown')} "
                        f"({chunk.get('document_type', 'document')}){score_str}\n"
                        f"{str(chunk.get('chunk_text', ''))[:2000]}"
                    )
                evidence_parts.append("\n".join(lines))
            else:
                evidence_parts.append(
                    "DOCUMENT RETRIEVAL RESULTS: No relevant document chunks were found "
                    "for this query in the authorized patient records."
                )

        state.aggregated_evidence = "\n\n".join(evidence_parts) if evidence_parts else ""
        state.current_step = "evidence_aggregated"

        return state
    
    def _synthesize_response(self, state: OrchestratorState) -> OrchestratorState:
        """
        Synthesize response using Bedrock.

        Args:
            state: Current orchestrator state

        Returns:
            Updated state with final response
        """
        logger.info(f"[AI ORCHESTRATOR] === RESPONSE SYNTHESIS START ===")
        logger.info(f"[AI ORCHESTRATOR] User Query: {state.user_query}")

        # Explicit "don't know" path: data-seeking intents with no evidence
        # get a deterministic answer instead of an LLM guess.
        primary_intent = (
            state.intent_classification.primary_intent
            if state.intent_classification else None
        )
        data_intents = {"sql_query", "rag_search", "analytics", "patient_context"}
        if primary_intent in data_intents and not self._has_evidence(state):
            state.final_response = (
                "I don't have enough information in the available records to answer that. "
                "The requested data was not found in the clinic's database or uploaded documents. "
                "Please verify the patient ID or try rephrasing your question."
            )
            state.current_step = "response_synthesized"
            logger.info("[AI ORCHESTRATOR] No evidence found - returning explicit don't-know response")
            return state

        if not self.bedrock_service.is_available():
            # Fallback to simple response if Bedrock not available
            logger.warning(f"[AI ORCHESTRATOR] Bedrock not available, using fallback response")
            state.final_response = self._generate_fallback_response(state)
            state.current_step = "response_synthesized"
            return state

        from app.schemas.ai import BedrockRequest

        # Generate system prompt
        system_prompt = self.bedrock_service.generate_system_prompt(state.context)
        logger.info(f"[AI ORCHESTRATOR] System Prompt generated")

        # Format prompt with context
        prompt = self.bedrock_service.format_prompt_with_context(
            state.user_query,
            state.tool_results,
            conversation_history=state.conversation_history
        )

        logger.info(f"[AI ORCHESTRATOR] Prompt sent to Bedrock: {prompt}")
        logger.info(f"[AI ORCHESTRATOR] Tool Results: {json.dumps(state.tool_results, indent=2)}")

        # Invoke Bedrock
        bedrock_request = BedrockRequest(
            prompt=prompt,
            model_id=self.bedrock_service.model_id,
            max_tokens=1500,
            temperature=0.3,  # Low temperature for grounded, faithful answers
            system_prompt=system_prompt
        )

        # Check if guardrails configuration is available
        guardrails_config = self.guardrails_service.get_default_config()
        if guardrails_config.guardrail_id and guardrails_config.guardrail_version:
            # Use Bedrock Guardrails for actual AWS guardrail enforcement
            logger.info(f"[AI ORCHESTRATOR] Using Bedrock Guardrails")
            bedrock_response = self.bedrock_service.invoke_with_guardrails(
                bedrock_request,
                guardrails_config
            )
        else:
            # Fall back to regular invocation without guardrails
            logger.info(f"[AI ORCHESTRATOR] No guardrails configured, using regular invocation")
            bedrock_response = self.bedrock_service.invoke_model(bedrock_request)

        logger.info(f"[AI ORCHESTRATOR] Bedrock Response: {bedrock_response.text}")
        state.final_response = bedrock_response.text
        self._last_llm_meta = {
            "tokens_used": bedrock_response.tokens_used,
            "model_id": bedrock_response.model_id,
        }
        state.current_step = "response_synthesized"

        logger.info(f"[AI ORCHESTRATOR] === RESPONSE SYNTHESIS COMPLETE ===")

        return state
    
    def _generate_fallback_response(self, state: OrchestratorState) -> str:
        """Generate a fallback response when Bedrock is not available."""
        response_parts = [f"Based on the available data, here's what I found:\n\n"]
        
        if 'sql' in state.tool_results:
            response_parts.append(f"Database Query Results:\n{state.tool_results['sql']}\n")
        
        if 'rag' in state.tool_results:
            response_parts.append(f"Document Search Results:\n{state.tool_results['rag']}\n")

        response_parts.append(
            "\nNote: Full AI synthesis requires Bedrock configuration. "
            "This is a summary of the raw tool results."
        )
        
        return "".join(response_parts)
    
    def _apply_guardrails(self, state: OrchestratorState) -> OrchestratorState:
        """
        Apply guardrails to ensure safe output.
        
        Args:
            state: Current orchestrator state
            
        Returns:
            Updated state with guarded response
        """
        guardrails_config = self.guardrails_service.get_default_config()
        
        # Validate output
        is_valid, blocked_reasons, filtered_text = self.guardrails_service.validate_output(
            state.final_response,
            guardrails_config
        )
        
        # Apply system prompt constraints
        state.final_response = self.guardrails_service.apply_system_prompt_constraints(
            filtered_text
        )

        guard_meta = {
            "safety_valid": is_valid,
            "blocked_reasons": blocked_reasons,
            "grounded": None,
            "unsupported_claims": [],
        }

        # Provenance check: verify response claims are supported by the
        # retrieved evidence (Guardrails AI validator backed by Bedrock)
        if self.grounding_service is not None:
            sources = self._collect_grounding_sources(state)
            if sources:
                grounding = self.grounding_service.validate_response(
                    state.final_response, sources
                )
                guard_meta["grounded"] = grounding.get("grounded")
                guard_meta["unsupported_claims"] = grounding.get(
                    "unsupported_claims", []
                )
                guard_meta["grounding_checked"] = grounding.get("checked", False)
                if grounding.get("checked") and not grounding.get("grounded"):
                    claims = grounding.get("unsupported_claims", [])
                    logger.warning(
                        f"[AI ORCHESTRATOR] Ungrounded claims detected: {claims}"
                    )
                    state.final_response += (
                        "\n\n[Verification notice: Some details in this response "
                        "could not be fully verified against the retrieved "
                        "records. Please cross-check with the source documents.]"
                    )

        # Strip markdown formatting - the chat UI renders plain text, so
        # LLM-emitted **bold**, *italic*, `code`, and # headings would show
        # as literal characters.
        state.final_response = self._strip_markdown(state.final_response)

        self._last_guardrail_meta = guard_meta
        state.current_step = "guardrails_applied"

        return state

    @staticmethod
    def _strip_markdown(text: str) -> str:
        """Remove markdown emphasis/heading markers, keeping plain text."""
        if not text:
            return text
        # Heading markers at line start
        text = re.sub(r'(?m)^#{1,6}\s*', '', text)
        # Bold/italic markers and inline code backticks
        text = text.replace('**', '').replace('__', '')
        text = re.sub(r'(?<!\w)\*([^*\n]+)\*(?!\w)', r'\1', text)
        text = text.replace('`', '')
        # Collapse 3+ blank lines left behind
        text = re.sub(r'\n{3,}', '\n\n', text)
        return text.strip()

    def _collect_grounding_sources(self, state: OrchestratorState) -> List[str]:
        """
        Collect evidence texts (document chunks + SQL results) that the
        final response is allowed to be grounded in.
        """
        sources: List[str] = []

        rag_result = state.tool_results.get('rag') or {}
        for chunk in rag_result.get('chunks', []):
            text = chunk.get('chunk_text') if isinstance(chunk, dict) else getattr(chunk, 'chunk_text', None)
            if text:
                sources.append(str(text))

        sql_result = state.tool_results.get('sql') or {}
        results = sql_result.get('results')
        if results:
            sources.append(
                "DATABASE QUERY RESULTS:\n" + json.dumps(results[:50], default=str)
            )

        return sources
    
    def _extract_sources(self, state: OrchestratorState) -> List[Dict[str, Any]]:
        """Extract source references from tool results."""
        sources = []
        
        if 'rag' in state.tool_results:
            for chunk in state.tool_results['rag'].get('chunks', []):
                sources.append({
                    "type": "document",
                    "source": chunk.get('source_filename', ''),
                    "document_type": chunk.get('document_type', ''),
                    "similarity": chunk.get('similarity', 0.0)
                })
        
        if 'sql' in state.tool_results:
            sources.append({
                "type": "database",
                "row_count": state.tool_results['sql'].get('row_count', 0)
            })
        
        return sources
    
    def _has_evidence(self, state: OrchestratorState) -> bool:
        """
        Determine whether any tool produced usable evidence.
        Used to trigger the explicit "don't know" path instead of
        letting the LLM guess.
        """
        for tool_name, result in state.tool_results.items():
            if not isinstance(result, dict):
                continue
            # A successfully executed SQL query is evidence even with 0 rows -
            # "no matching records" is a valid, honest answer. Only failed
            # executions (no executed_sql) don't count.
            if tool_name == 'sql' and result.get('executed_sql'):
                return True
            if tool_name == 'rag' and result.get('chunk_count', 0) > 0:
                return True
            if tool_name == 'multi_tool' and isinstance(result, dict):
                for sub_result in result.values():
                    if isinstance(sub_result, dict) and (
                        sub_result.get('executed_sql')
                        or sub_result.get('results')
                        or sub_result.get('chunk_count', 0) > 0
                    ):
                        return True
        return False

    def _needs_patient_clarification(self, state: OrchestratorState) -> bool:
        """
        True when the query is patient-specific but no patient could be
        resolved, so the UI can ask for a client ID instead of guessing.
        """
        if state.patient_id:
            return False
        primary_intent = (
            state.intent_classification.primary_intent
            if state.intent_classification else None
        )
        if primary_intent != 'patient_context':
            return False
        query = (state.standalone_query or state.user_query).lower()
        return any(k in query for k in ('patient', 'client', 'tell me about', 'ayu-'))

    def _calculate_confidence(self, state: OrchestratorState) -> Optional[float]:
        """Calculate confidence score based on tool execution success."""
        if not state.execution_history:
            return None
        
        successful_tools = sum(1 for t in state.execution_history if t.success)
        total_tools = len(state.execution_history)
        
        if total_tools == 0:
            return None
        
        return successful_tools / total_tools
    
    def chat(self, request: ChatRequest) -> ChatResponse:
        """
        Handle a chat request from the frontend.
        
        Args:
            request: ChatRequest with message and context
            
        Returns:
            ChatResponse with AI response
        """
        # Convert to orchestration request
        orchestration_request = OrchestrationRequest(
            query=request.message,
            patient_id=request.patient_id,
            consultation_id=request.consultation_id,
            context=request.context,
            history=request.history or []
        )

        # Orchestrate
        orchestration_response = self.orchestrate(orchestration_request)

        # Convert to chat response
        last_state = getattr(self, '_last_state', None)
        requires_clarification = (
            self._needs_patient_clarification(last_state)
            if last_state is not None else False
        )

        return ChatResponse(
            response=orchestration_response.final_response,
            sources=orchestration_response.sources,
            tool_executions=orchestration_response.tool_executions,
            confidence=orchestration_response.confidence,
            requires_clarification=requires_clarification,
            suggested_questions=(
                ["Which patient are you asking about? Please provide the client ID (e.g., AYU-000001)."]
                if requires_clarification else []
            )
        )
