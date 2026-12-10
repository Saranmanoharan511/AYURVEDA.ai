"""
RAG Service

Service for Retrieval-Augmented Generation (RAG) with patient-aware retrieval.
This service handles semantic search over document chunks using pgvector,
with strict enforcement of patient authorization boundaries.

Key Features:
- Patient-scoped retrieval (WHERE patient_id = authorized_patient_id)
- Consultation filtering
- Document type filtering
- Vector similarity search using pgvector
- Authorization enforcement
- Source reference tracking
"""

import logging
import uuid
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import func, and_, or_
from sqlalchemy.sql import text, literal_column
from app.services.embedding_service import embedding_service
from app.models.document_chunk import DocumentChunk
from app.schemas.document_processing import RAGRetrievalRequest, RAGRetrievalResult, RAGRetrievalResponse

import re

logger = logging.getLogger(__name__)

# Reciprocal Rank Fusion constant (standard value from the RRF paper)
RRF_K = 60

# English function words dropped before building the OR tsquery for the keyword retrieval leg.
_KEYWORD_STOPWORDS = {
    "what", "when", "where", "which", "who", "whom", "whose", "why", "how",
    "does", "did", "done", "doing", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "having", "can", "could", "will", "would", "shall",
    "should", "may", "might", "must", "the", "and", "for", "are", "but", "not",
    "you", "your", "yours", "our", "ours", "their", "theirs", "his", "her",
    "hers", "its", "this", "that", "these", "those", "there", "here", "with",
    "from", "into", "about", "over", "under", "again", "once", "than", "then",
    "also", "just", "only", "very", "much", "many", "some", "any", "all",
    "each", "other", "such", "same", "own", "both", "few", "more", "most",
    "show", "tell", "give", "list", "find", "get", "got", "say", "says",
}


class RAGService:
    """Service for RAG retrieval with patient authorization."""
    
    def __init__(self):
        self.embedding_service = embedding_service
    
    def retrieve_relevant_chunks(
        self,
        query: str,
        patient_id: str,
        db: Session,
        consultation_id: Optional[str] = None,
        document_type: Optional[str] = None,
        top_k: int = 5,
        min_similarity: float = 0.7
    ) -> RAGRetrievalResponse:
        """
        Retrieve relevant document chunks for a query with patient authorization.
        
        Args:
            query: Query text to search for
            patient_id: Patient ID for authorization filtering (CRITICAL)
            db: Database session
            consultation_id: Optional consultation ID filter
            document_type: Optional document type filter
            top_k: Number of top results to return
            min_similarity: Minimum similarity threshold
            
        Returns:
            RAGRetrievalResponse with relevant chunks
            
        Raises:
            ValueError: If query is empty or patient_id is not provided
        """
        logger.info(f"RAG retrieval request - Query: '{query[:100]}...', Patient ID: {patient_id}, Top-K: {top_k}, Min Similarity: {min_similarity}")
        
        if consultation_id:
            logger.debug(f"Filtering by consultation_id: {consultation_id}")
        if document_type:
            logger.debug(f"Filtering by document_type: {document_type}")
        
        if not query or not query.strip():
            logger.error("Query cannot be empty")
            raise ValueError("Query cannot be empty")
        
        if not patient_id:
            logger.error("Patient ID is required for authorization")
            raise ValueError("Patient ID is required for authorization")
        
        # Generate embedding for the query
        logger.debug("Generating query embedding")
        query_embedding = self.embedding_service.generate_embedding(query)
        
        if not query_embedding:
            logger.error("Failed to generate query embedding")
            raise ValueError("Failed to generate query embedding")
        
        logger.debug(f"Query embedding generated with dimensions {len(query_embedding)}")
        
        # Build the base query with patient authorization filter
        # CRITICAL: Always filter by patient_id to prevent cross-patient retrieval
        logger.debug(f"Building query with patient authorization filter for patient_id: {patient_id}")
        base_query = db.query(DocumentChunk).filter(
            DocumentChunk.patient_id == patient_id
        )
        
        # Add optional filters
        if consultation_id:
            base_query = base_query.filter(
                DocumentChunk.consultation_id == consultation_id
            )
            logger.debug(f"Applied consultation_id filter: {consultation_id}")
        
        if document_type:
            base_query = base_query.filter(
                DocumentChunk.document_type == document_type
            )
            logger.debug(f"Applied document_type filter: {document_type}")
        
        # Only retrieve chunks that have embeddings
        base_query = base_query.filter(
            DocumentChunk.embedding.isnot(None)
        )
        
        # Try to use pgvector vector similarity search if available
        try:
            # Check if embedding_vector column exists
            db.execute(text("SELECT embedding_vector FROM document_chunks LIMIT 1"))
            
            logger.info("Using pgvector similarity search")
            
            # Use pgvector cosine similarity search
            # Convert embedding array to vector format for pgvector
            embedding_array_str = f"[{','.join(str(x) for x in query_embedding)}]"

            # Inline the vector literal: it is generated internally from
            # float embedding values only, so it cannot contain injection.
            # (A :bindparam inside text() is not reliably propagated through
            # ORM add_columns() and previously broke the vector leg.)
            similarity_expr = literal_column(
                f"1 - (embedding_vector <=> '{embedding_array_str}'::vector)"
            ).label('similarity')

            results = base_query.add_columns(
                similarity_expr
            ).order_by(
                text('similarity DESC')
            ).limit(top_k).all()
            
            # Filter by minimum similarity
            results = [r for r in results if r.similarity >= min_similarity]
            
            logger.info(f"pgvector search returned {len(results)} results above similarity threshold {min_similarity}")
            
        except Exception as e:
            # Fall back to keyword-based retrieval if pgvector not available
            logger.warning(f"pgvector search failed, falling back to keyword search: {str(e)}")
            
            keyword_conditions = []
            query_words = query.lower().split()
            for word in query_words:
                if len(word) > 3:  # Only meaningful words
                    keyword_conditions.append(
                        DocumentChunk.chunk_text.ilike(f'%{word}%')
                    )
            
            if keyword_conditions:
                base_query = base_query.filter(
                    or_(*keyword_conditions)
                )
            
            # Order by creation date (most recent first) and limit
            results = base_query.order_by(
                DocumentChunk.created_at.desc()
            ).limit(top_k).all()
            
            logger.info(f"Keyword search returned {len(results)} results")
        
        # Convert results to RAGRetrievalResult objects
        retrieval_results = []
        for result in results:
            # Handle different result types:
            # 1. SQLAlchemy 2.0 Row objects from add_columns() (with similarity as attribute)
            # 2. Tuple results (chunk, similarity)
            # 3. Plain chunk objects (keyword match)
            
            if hasattr(result, 'similarity'):
                # SQLAlchemy 2.0 Row object from add_columns()
                # The chunk is the first element or accessible via DocumentChunk
                if hasattr(result, 'DocumentChunk'):
                    chunk = result.DocumentChunk
                else:
                    chunk = result[0]
                similarity = result.similarity
            elif isinstance(result, tuple):
                # Tuple result (chunk, similarity)
                chunk = result[0]
                similarity = result[1] if len(result) > 1 else 0.8
            else:
                # Plain chunk object (keyword match)
                chunk = result
                similarity = 0.8  # Default score for keyword match
            
            retrieval_results.append(RAGRetrievalResult(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                patient_id=chunk.patient_id,
                consultation_id=chunk.consultation_id,
                chunk_index=chunk.chunk_index,
                chunk_text=chunk.chunk_text,
                similarity_score=similarity,
                metadata=chunk.chunk_metadata,
                source_filename=chunk.source_filename,
                document_type=chunk.document_type
            ))
        
        logger.info(f"RAG retrieval complete: {len(retrieval_results)} chunks retrieved for patient {patient_id}")
        
        return RAGRetrievalResponse(
            query=query,
            results=retrieval_results,
            total_results=len(retrieval_results)
        )
    
    def retrieve_by_keywords(
        self,
        keywords: List[str],
        patient_id: str,
        db: Session,
        consultation_id: Optional[str] = None,
        document_type: Optional[str] = None,
        top_k: int = 5
    ) -> RAGRetrievalResponse:
        """
        Retrieve document chunks by keyword matching with patient authorization.
        
        Args:
            keywords: List of keywords to search for
            patient_id: Patient ID for authorization filtering (CRITICAL)
            db: Database session
            consultation_id: Optional consultation ID filter
            document_type: Optional document type filter
            top_k: Number of top results to return
            
        Returns:
            RAGRetrievalResponse with matching chunks
        """
        logger.info(f"Keyword retrieval request - Keywords: {keywords}, Patient ID: {patient_id}, Top-K: {top_k}")
        
        if not keywords:
            logger.error("Keywords cannot be empty")
            raise ValueError("Keywords cannot be empty")
        
        if not patient_id:
            logger.error("Patient ID is required for authorization")
            raise ValueError("Patient ID is required for authorization")
        
        # Build query with patient authorization filter
        # CRITICAL: Always filter by patient_id
        logger.debug(f"Building keyword search query with patient authorization filter for patient_id: {patient_id}")
        base_query = db.query(DocumentChunk).filter(
            DocumentChunk.patient_id == patient_id
        )
        
        # Add optional filters
        if consultation_id:
            base_query = base_query.filter(
                DocumentChunk.consultation_id == consultation_id
            )
            logger.debug(f"Applied consultation_id filter: {consultation_id}")
        
        if document_type:
            base_query = base_query.filter(
                DocumentChunk.document_type == document_type
            )
            logger.debug(f"Applied document_type filter: {document_type}")
        
        # Add keyword matching using ILIKE (case-insensitive)
        keyword_conditions = []
        for keyword in keywords:
            keyword_conditions.append(
                DocumentChunk.chunk_text.ilike(f'%{keyword}%')
            )
        
        if keyword_conditions:
            base_query = base_query.filter(
                or_(*keyword_conditions)
            )
        
        # Order by creation date (most recent first) and limit
        results = base_query.order_by(
            DocumentChunk.created_at.desc()
        ).limit(top_k).all()
        
        logger.info(f"Keyword search returned {len(results)} results")
        
        # Convert results to RAGRetrievalResult objects
        retrieval_results = []
        for chunk in results:
            retrieval_results.append(RAGRetrievalResult(
                chunk_id=chunk.id,
                document_id=chunk.document_id,
                patient_id=chunk.patient_id,
                consultation_id=chunk.consultation_id,
                chunk_index=chunk.chunk_index,
                chunk_text=chunk.chunk_text,
                similarity_score=1.0,  # Perfect match for keyword search
                metadata=chunk.chunk_metadata,
                source_filename=chunk.source_filename,
                document_type=chunk.document_type
            ))
        
        return RAGRetrievalResponse(
            query=' '.join(keywords),
            results=retrieval_results,
            total_results=len(retrieval_results)
        )
    
    def get_patient_context(
        self,
        patient_id: str,
        db: Session,
        consultation_id: Optional[str] = None,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Get a comprehensive context for a patient including all document chunks.
        
        Args:
            patient_id: Patient ID for authorization filtering (CRITICAL)
            db: Database session
            consultation_id: Optional consultation ID filter
            limit: Maximum number of chunks to retrieve
            
        Returns:
            List of document chunks for patient context
        """
        logger.info(f"Getting patient context - Patient ID: {patient_id}, Consultation ID: {consultation_id}, Limit: {limit}")
        
        if not patient_id:
            logger.error("Patient ID is required for authorization")
            raise ValueError("Patient ID is required for authorization")
        
        # Build query with patient authorization filter
        # CRITICAL: Always filter by patient_id
        logger.debug(f"Building patient context query with patient authorization filter for patient_id: {patient_id}")
        base_query = db.query(DocumentChunk).filter(
            DocumentChunk.patient_id == patient_id
        )
        
        # Add optional consultation filter
        if consultation_id:
            base_query = base_query.filter(
                DocumentChunk.consultation_id == consultation_id
            )
            logger.debug(f"Applied consultation_id filter: {consultation_id}")
        
        # Order by document and chunk index
        results = base_query.order_by(
            DocumentChunk.document_id,
            DocumentChunk.chunk_index
        ).limit(limit).all()
        
        logger.info(f"Retrieved {len(results)} chunks for patient context")
        
        # Convert to dictionaries
        context = []
        for chunk in results:
            context.append(chunk.to_dict())
        
        return context
    
    def retrieve_hybrid_chunks(
        self,
        query: str,
        patient_ids: List[str],
        db: Session,
        consultation_id: Optional[str] = None,
        document_type: Optional[str] = None,
        candidate_pool_size: int = 30,
    ) -> List[Dict[str, Any]]:
        """
        Hybrid retrieval combining vector similarity and full-text keyword
        search, fused with Reciprocal Rank Fusion (RRF).

        Authorization is enforced by restricting results to the provided
        patient_ids (the doctor's own patients). Both legs contribute
        candidates; RRF merges them so a chunk strong in either signal
        ranks well.

        Args:
            query: Search query text
            patient_ids: Authorized patient IDs (internal UUIDs as strings)
            db: Database session
            consultation_id: Optional consultation filter
            document_type: Optional document type filter
            candidate_pool_size: Candidates fetched per leg before fusion

        Returns:
            List of chunk dicts ordered by RRF score, each containing
            vector_rank, keyword_rank, rrf_score and similarity fields.
        """
        if not query or not query.strip():
            raise ValueError("Query cannot be empty")
        if not patient_ids:
            raise ValueError("At least one patient ID is required for authorization")

        # Normalize to UUID objects; drop anything unparseable
        allowed_patient_ids = []
        for pid in patient_ids:
            try:
                allowed_patient_ids.append(uuid.UUID(str(pid)))
            except (ValueError, AttributeError, TypeError):
                logger.warning(f"Skipping invalid patient_id for hybrid retrieval: {pid}")
        if not allowed_patient_ids:
            raise ValueError("No valid patient IDs for authorization")

        logger.info(
            f"Hybrid retrieval - Query: '{query[:80]}...', "
            f"Patients: {len(allowed_patient_ids)}, Pool: {candidate_pool_size}"
        )

        vector_ranked = self._vector_search_leg(
            query, allowed_patient_ids, db,
            consultation_id, document_type, candidate_pool_size
        )
        keyword_ranked = self._keyword_search_leg(
            query, allowed_patient_ids, db,
            consultation_id, document_type, candidate_pool_size
        )

        # Reciprocal Rank Fusion over both ranked lists
        fused: Dict[Any, Dict[str, Any]] = {}
        for rank, chunk in enumerate(vector_ranked, start=1):
            entry = fused.setdefault(chunk.id, self._chunk_entry(chunk))
            entry["vector_rank"] = rank
            entry["similarity"] = chunk._hybrid_similarity
            entry["rrf_score"] += 1.0 / (RRF_K + rank)

        for rank, chunk in enumerate(keyword_ranked, start=1):
            entry = fused.setdefault(chunk.id, self._chunk_entry(chunk))
            entry["keyword_rank"] = rank
            entry["rrf_score"] += 1.0 / (RRF_K + rank)

        candidates = sorted(fused.values(), key=lambda c: c["rrf_score"], reverse=True)
        logger.info(
            f"Hybrid retrieval complete: {len(vector_ranked)} vector + "
            f"{len(keyword_ranked)} keyword candidates -> {len(candidates)} fused"
        )
        return candidates

    def _chunk_entry(self, chunk: DocumentChunk) -> Dict[str, Any]:
        """Build the candidate dict for a chunk."""
        return {
            "chunk_id": str(chunk.id),
            "document_id": str(chunk.document_id),
            "patient_id": str(chunk.patient_id),
            "consultation_id": str(chunk.consultation_id) if chunk.consultation_id else None,
            "chunk_index": chunk.chunk_index,
            "chunk_text": chunk.chunk_text,
            "similarity": None,
            "vector_rank": None,
            "keyword_rank": None,
            "rrf_score": 0.0,
            "source_filename": chunk.source_filename,
            "document_type": chunk.document_type,
            "metadata": chunk.chunk_metadata,
        }

    def _authorized_chunk_query(
        self,
        db: Session,
        patient_ids: List[uuid.UUID],
        consultation_id: Optional[str],
        document_type: Optional[str],
        require_embedding: bool = False,
    ):
        """Base DocumentChunk query restricted to authorized patients."""
        query = db.query(DocumentChunk).filter(
            DocumentChunk.patient_id.in_(patient_ids)
        )
        if consultation_id:
            try:
                query = query.filter(DocumentChunk.consultation_id == uuid.UUID(str(consultation_id)))
            except (ValueError, AttributeError, TypeError):
                query = query.filter(DocumentChunk.consultation_id == consultation_id)
        if document_type:
            query = query.filter(DocumentChunk.document_type == document_type)
        if require_embedding:
            query = query.filter(DocumentChunk.embedding_vector.isnot(None))
        return query

    def _vector_search_leg(
        self,
        query: str,
        patient_ids: List[uuid.UUID],
        db: Session,
        consultation_id: Optional[str],
        document_type: Optional[str],
        limit: int,
    ) -> List[DocumentChunk]:
        """Vector similarity leg of hybrid retrieval (pgvector cosine)."""
        try:
            query_embedding = self.embedding_service.generate_embedding(query)
            if not query_embedding:
                logger.warning("Vector leg skipped: no query embedding")
                return []

            embedding_array_str = f"[{','.join(str(x) for x in query_embedding)}]"
            similarity_expr = literal_column(
                f"1 - (embedding_vector <=> '{embedding_array_str}'::vector)"
            ).label("similarity")

            base_query = self._authorized_chunk_query(
                db, patient_ids, consultation_id, document_type, require_embedding=True
            )
            rows = (
                base_query
                .add_columns(similarity_expr)
                .order_by(text("similarity DESC"))
                .limit(limit)
                .all()
            )

            chunks = []
            for row in rows:
                chunk = row[0]
                try:
                    chunk._hybrid_similarity = float(row.similarity)
                except (AttributeError, TypeError, ValueError):
                    chunk._hybrid_similarity = 0.0
                chunks.append(chunk)
            return chunks
        except Exception as e:
            logger.warning(f"Vector search leg failed, continuing with keyword leg only: {e}")
            return []

    def _keyword_search_leg(
        self,
        query: str,
        patient_ids: List[uuid.UUID],
        db: Session,
        consultation_id: Optional[str],
        document_type: Optional[str],
        limit: int,
    ) -> List[DocumentChunk]:
        """Full-text keyword leg of hybrid retrieval (Postgres tsvector)."""
        base_query = self._authorized_chunk_query(
            db, patient_ids, consultation_id, document_type
        )

        try:
            # PostgreSQL full-text search. plainto/websearch_to_tsquery AND
            # every term, which never matches natural-language questions -
            # build an OR tsquery from the meaningful terms instead so any
            # term hit contributes, ranked by ts_rank coverage.
            tsvector = func.to_tsvector('english', DocumentChunk.chunk_text)
            terms = [
                t for t in re.findall(r"[a-zA-Z]{4,}", query.lower())
                if t not in _KEYWORD_STOPWORDS
            ]
            if not terms:
                return []
            or_tsquery = func.to_tsquery('english', ' | '.join(terms))
            rank_expr = func.ts_rank(tsvector, or_tsquery)
            rows = (
                base_query
                .filter(tsvector.op('@@')(or_tsquery))
                .order_by(rank_expr.desc())
                .limit(limit)
                .all()
            )
            return list(rows)
        except Exception as e:
            logger.warning(f"tsvector keyword leg failed, falling back to ILIKE: {e}")

        # ILIKE fallback: OR over meaningful query terms
        keyword_conditions = []
        for word in query.lower().split():
            if len(word) > 3:
                keyword_conditions.append(
                    DocumentChunk.chunk_text.ilike(f'%{word}%')
                )
        if not keyword_conditions:
            return []
        return list(
            base_query.filter(or_(*keyword_conditions))
            .order_by(DocumentChunk.created_at.desc())
            .limit(limit)
            .all()
        )

    def verify_patient_access(
        self,
        chunk_id: str,
        patient_id: str,
        db: Session
    ) -> bool:
        """
        Verify that a chunk belongs to the specified patient.
        
        Args:
            chunk_id: ID of the chunk
            patient_id: Patient ID to verify against
            db: Database session
            
        Returns:
            True if chunk belongs to patient, False otherwise
        """
        logger.debug(f"Verifying patient access - Chunk ID: {chunk_id}, Patient ID: {patient_id}")
        
        chunk = db.query(DocumentChunk).filter(
            DocumentChunk.id == chunk_id
        ).first()
        
        if not chunk:
            logger.warning(f"Chunk {chunk_id} not found")
            return False
        
        has_access = str(chunk.patient_id) == patient_id
        logger.debug(f"Patient access verification result: {has_access}")
        
        return has_access


# Singleton instance
rag_service = RAGService()
