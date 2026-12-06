"""
RAG Tool Service

Connects pgvector retrieval for patient-scoped document chunks.
This tool provides semantic search capabilities with strict patient authorization.
"""

import time
import logging
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.services.rag_service import RAGService
from app.services.rerank_service import rerank_service
from app.core.config import settings
from app.schemas.ai import RAGToolRequest, RAGToolResponse

logger = logging.getLogger(__name__)


class RAGTool:
    """
    RAG Tool for patient-aware semantic document retrieval.
    
    This tool wraps the RAG service and provides a clean interface
    for the AI orchestrator to retrieve relevant document chunks.
    
    CRITICAL: All retrievals enforce WHERE patient_id = authorized_patient_id
    to prevent cross-patient data leakage.
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.rag_service = RAGService()
    
    def retrieve(self, request: RAGToolRequest) -> RAGToolResponse:
        """
        Retrieve semantically relevant document chunks for a patient.
        
        Args:
            request: RAGToolRequest with query, patient_id, and filters
            
        Returns:
            RAGToolResponse with retrieved chunks and metadata
        """
        start_time = time.time()
        
        logger.info(f"RAG Tool retrieve called - Query: '{request.query[:100]}...', Patient ID: {request.patient_id}")
        
        try:
            # Use the existing RAG service for retrieval
            result = self.rag_service.retrieve_relevant_chunks(
                query=request.query,
                patient_id=request.patient_id,
                db=self.db,
                consultation_id=request.consultation_id,
                document_type=request.document_type,
                top_k=request.top_k,
                min_similarity=request.min_similarity
            )
            
            retrieval_time = (time.time() - start_time) * 1000
            
            logger.info(f"RAG Tool retrieved {len(result.results)} chunks in {retrieval_time:.2f}ms")
            
            # Format chunks for AI consumption
            formatted_chunks = []
            for chunk_result in result.results:
                formatted_chunks.append({
                    "chunk_id": str(chunk_result.chunk_id),
                    "chunk_text": chunk_result.chunk_text,
                    "similarity": chunk_result.similarity_score,
                    "document_type": chunk_result.document_type,
                    "source_filename": chunk_result.source_filename,
                    "consultation_id": str(chunk_result.consultation_id) if chunk_result.consultation_id else None,
                    "metadata": chunk_result.metadata
                })
            
            logger.debug(f"Formatted {len(formatted_chunks)} chunks for AI consumption")
            
            return RAGToolResponse(
                query=request.query,
                chunks=formatted_chunks,
                chunk_count=len(formatted_chunks),
                retrieval_time_ms=retrieval_time
            )
            
        except Exception as e:
            retrieval_time = (time.time() - start_time) * 1000
            logger.error(f"RAG Tool retrieval failed after {retrieval_time:.2f}ms: {str(e)}")
            raise Exception(f"RAG Tool retrieval failed: {str(e)}")
    
    def retrieve_hybrid(
        self,
        query: str,
        patient_id: Optional[str] = None,
        doctor_id: Optional[str] = None,
        consultation_id: Optional[str] = None,
        document_type: Optional[str] = None,
        top_k: int = 8,
    ) -> RAGToolResponse:
        """
        Hybrid retrieval: vector + keyword search fused with RRF,
        then reranked with Amazon Bedrock Rerank when available.

        Scope resolution:
        - patient_id given  -> search only that patient's chunks
        - doctor_id given   -> search chunks of patients this doctor has
                               consultations with (authorization preserved)
        - neither           -> raises ValueError

        Args:
            query: Search query
            patient_id: Internal patient UUID (optional)
            doctor_id: Internal doctor/user UUID for scoped search (optional)
            consultation_id: Optional consultation filter
            document_type: Optional document type filter
            top_k: Final number of chunks to return

        Returns:
            RAGToolResponse with reranked chunks
        """
        start_time = time.time()

        patient_ids = self._resolve_patient_scope(patient_id, doctor_id)
        if not patient_ids:
            raise ValueError(
                "No authorized patient scope for document retrieval. "
                "Specify a patient or ensure the doctor has consultations."
            )

        logger.info(
            f"RAG hybrid retrieve - Query: '{query[:80]}...', "
            f"Scope: {len(patient_ids)} patient(s)"
        )

        candidates = self.rag_service.retrieve_hybrid_chunks(
            query=query,
            patient_ids=patient_ids,
            db=self.db,
            consultation_id=consultation_id,
            document_type=document_type,
            candidate_pool_size=settings.RAG_CANDIDATE_POOL_SIZE,
        )

        if not candidates:
            retrieval_time = (time.time() - start_time) * 1000
            return RAGToolResponse(
                query=query,
                chunks=[],
                chunk_count=0,
                retrieval_time_ms=retrieval_time
            )

        # Rerank the fused candidate pool with Bedrock Rerank.
        # Documents are truncated to keep the rerank payload reasonable.
        pool_size = min(len(candidates), max(top_k * 3, top_k))
        pool = candidates[:pool_size]
        doc_texts = [c["chunk_text"][:2000] for c in pool]

        ranked = rerank_service.rerank(query, doc_texts, top_n=top_k)

        if ranked:
            # ranked: list of (index_into_pool, relevance_score)
            ordered = []
            for idx, score in ranked:
                if 0 <= idx < len(pool):
                    chunk = dict(pool[idx])
                    chunk["similarity"] = score
                    chunk["rerank_score"] = score
                    ordered.append(chunk)
            # Pad with remaining RRF-ordered candidates if rerank returned fewer
            seen = {c["chunk_id"] for c in ordered}
            for c in pool:
                if len(ordered) >= top_k:
                    break
                if c["chunk_id"] not in seen:
                    ordered.append(c)
            final_chunks = ordered[:top_k]
        else:
            # Rerank unavailable -> fall back to RRF ordering
            final_chunks = pool[:top_k]

        formatted_chunks = [
            {
                "chunk_id": c["chunk_id"],
                "chunk_text": c["chunk_text"],
                "similarity": c.get("similarity") or c.get("rrf_score", 0.0),
                "rerank_score": c.get("rerank_score"),
                "rrf_score": c.get("rrf_score"),
                "vector_rank": c.get("vector_rank"),
                "keyword_rank": c.get("keyword_rank"),
                "document_type": c["document_type"],
                "source_filename": c["source_filename"],
                "consultation_id": c["consultation_id"],
                "patient_id": c["patient_id"],
                "metadata": c["metadata"]
            }
            for c in final_chunks
        ]

        retrieval_time = (time.time() - start_time) * 1000
        logger.info(
            f"RAG hybrid retrieved {len(formatted_chunks)} chunks "
            f"(rerank={'yes' if ranked else 'fallback-RRF'}) in {retrieval_time:.2f}ms"
        )

        return RAGToolResponse(
            query=query,
            chunks=formatted_chunks,
            chunk_count=len(formatted_chunks),
            retrieval_time_ms=retrieval_time
        )

    def _resolve_patient_scope(
        self,
        patient_id: Optional[str],
        doctor_id: Optional[str]
    ) -> List[str]:
        """
        Resolve the authorized patient scope for retrieval.

        - Explicit patient_id -> just that patient
        - doctor_id -> distinct patients the doctor has consultations with
        """
        if patient_id:
            return [str(patient_id)]

        if not doctor_id:
            return []

        from app.models.consultation import Consultation

        try:
            rows = self.db.execute(
                select(Consultation.patient_id)
                .where(Consultation.doctor_id == doctor_id)
                .distinct()
                .limit(500)
            ).all()
            return [str(row[0]) for row in rows if row[0]]
        except Exception as e:
            logger.error(f"Failed to resolve doctor patient scope: {e}")
            return []

    def retrieve_by_client_id(self, client_id: str, query: str, top_k: int = 5) -> RAGToolResponse:
        """
        Retrieve chunks using public client ID instead of internal patient ID.
        
        Args:
            client_id: Public client ID (e.g., AYU-000001)
            query: Search query
            top_k: Number of results to retrieve
            
        Returns:
            RAGToolResponse with retrieved chunks
        """
        logger.info(f"RAG Tool retrieve_by_client_id called - Client ID: {client_id}, Query: '{query[:100]}...'")
        
        # Convert client_id to patient_id using SQL Tool
        from app.services.sql_tool import SQLTool
        sql_tool = SQLTool(self.db)
        
        logger.debug(f"Converting client_id {client_id} to internal patient_id")
        patient_info = sql_tool.get_patient_by_client_id(client_id)
        if not patient_info:
            logger.error(f"Patient not found with client_id: {client_id}")
            raise ValueError(f"Patient not found with client_id: {client_id}")
        
        logger.debug(f"Client ID {client_id} resolved to patient_id: {patient_info['patient_id']}")
        
        # Create RAG request
        request = RAGToolRequest(
            query=query,
            patient_id=patient_info['patient_id'],
            top_k=top_k
        )
        
        return self.retrieve(request)
    
    def format_chunks_for_ai(self, response: RAGToolResponse) -> str:
        """
        Format retrieved chunks as a readable string for AI consumption.
        
        Args:
            response: RAGToolResponse
            
        Returns:
            Formatted chunks string
        """
        logger.debug(f"Formatting {response.chunk_count} chunks for AI consumption")
        
        if not response.chunks:
            logger.debug("No chunks to format")
            return "No relevant document chunks found."
        
        lines = [f"Found {response.chunk_count} relevant document chunks:\n"]
        
        for i, chunk in enumerate(response.chunks, 1):
            lines.append(f"Chunk {i} (Similarity: {chunk['similarity']:.2f}):")
            lines.append(f"  Source: {chunk['source_filename']} ({chunk['document_type']})")
            lines.append(f"  Content: {chunk['chunk_text'][:500]}...")
            if chunk['consultation_id']:
                lines.append(f"  Consultation: {chunk['consultation_id']}")
            lines.append("")
        
        formatted_text = "\n".join(lines)
        logger.debug(f"Formatted chunks text length: {len(formatted_text)}")
        
        return formatted_text
    
    def get_patient_document_summary(self, patient_id: str) -> Dict[str, Any]:
        """
        Get a summary of available documents for a patient.
        
        Args:
            patient_id: Patient internal ID
            
        Returns:
            Dictionary with document summary
        """
        logger.info(f"Getting patient document summary for patient_id: {patient_id}")
        
        from app.models.document_chunk import DocumentChunk
        from sqlalchemy import select, func
        
        query = select(
            DocumentChunk.document_type,
            func.count(DocumentChunk.id).label('chunk_count')
        ).where(
            DocumentChunk.patient_id == patient_id
        ).group_by(
            DocumentChunk.document_type
        )
        
        results = self.db.execute(query).all()
        
        summary = {
            "total_chunks": sum(row.chunk_count for row in results),
            "by_document_type": [
                {
                    "document_type": row.document_type,
                    "chunk_count": row.chunk_count
                }
                for row in results
            ]
        }
        
        logger.info(f"Patient document summary: {summary['total_chunks']} total chunks across {len(summary['by_document_type'])} document types")
        
        return summary
