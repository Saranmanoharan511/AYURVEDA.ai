"""
RAG unit tests.

These tests mock the database/embedding provider and verify validation,
scoping, formatting, and metadata handling. Real pgvector/Neon integration
remains deferred.
"""

import pytest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from uuid import uuid4

from app.services.rag_service import RAGService
from app.services.rag_tool import RAGTool
from app.models.document_chunk import DocumentChunk
from app.schemas.ai import RAGToolRequest

pytestmark = pytest.mark.qa


def _chunk(**overrides):
    data = {
        "id": uuid4(),
        "document_id": uuid4(),
        "patient_id": uuid4(),
        "consultation_id": uuid4(),
        "chunk_index": 0,
        "chunk_text": "Relevant patient report text",
        "embedding": [0.1, 0.2, 0.3],
        "chunk_metadata": {},
        "source_filename": "report.pdf",
        "document_type": "medical_report",
    }
    data.update(overrides)
    return DocumentChunk(**data)


def _rag_result(**overrides):
    data = {
        "chunk_id": uuid4(),
        "document_id": uuid4(),
        "patient_id": uuid4(),
        "consultation_id": uuid4(),
        "chunk_index": 0,
        "chunk_text": "Relevant patient report text",
        "similarity_score": 0.95,
        "metadata": {},
        "source_filename": "report.pdf",
        "document_type": "medical_report",
    }
    data.update(overrides)
    return SimpleNamespace(**data)


def _keyword_db(chunks):
    db = Mock()
    query = Mock()
    query.filter.return_value = query
    query.order_by.return_value = query
    query.limit.return_value = query
    query.all.return_value = chunks
    db.query.return_value = query
    # Force the keyword fallback path so no pgvector/DB vector column is needed.
    db.execute.side_effect = Exception("pgvector unavailable")
    return db, query


class TestRAGServiceValidation:
    def test_empty_query_rejected(self):
        rag_service = RAGService()
        with pytest.raises(ValueError, match="Query cannot be empty"):
            rag_service.retrieve_relevant_chunks(
                query="   ",
                patient_id=str(uuid4()),
                db=Mock(),
            )

    def test_missing_patient_id_rejected(self):
        rag_service = RAGService()
        with pytest.raises(ValueError, match="Patient ID is required"):
            rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id=None,
                db=Mock(),
            )

    def test_empty_patient_id_rejected(self):
        rag_service = RAGService()
        with pytest.raises(ValueError, match="Patient ID is required"):
            rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id="",
                db=Mock(),
            )


class TestRAGServiceRetrieval:
    @pytest.fixture
    def rag_service(self):
        return RAGService()

    def test_retrieve_returns_chunks_for_patient_scope(self, rag_service):
        patient_id = uuid4()
        chunk = _chunk(patient_id=patient_id)
        db, _ = _keyword_db([chunk])

        with patch.object(
            rag_service.embedding_service,
            "generate_embedding",
            return_value=[0.1, 0.2, 0.3],
        ):
            response = rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id=str(patient_id),
                db=db,
                top_k=5,
            )

        assert len(response.results) == 1
        assert response.results[0].chunk_text == chunk.chunk_text
        assert response.results[0].patient_id == patient_id
        db.query.assert_called_once()

    def test_retrieve_respects_top_k(self, rag_service):
        db, query = _keyword_db([_chunk()])

        with patch.object(
            rag_service.embedding_service,
            "generate_embedding",
            return_value=[0.1, 0.2, 0.3],
        ):
            rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id=str(uuid4()),
                db=db,
                top_k=3,
            )

        query.limit.assert_called_once_with(3)

    def test_retrieve_uses_default_top_k(self, rag_service):
        db, query = _keyword_db([_chunk()])

        with patch.object(
            rag_service.embedding_service,
            "generate_embedding",
            return_value=[0.1, 0.2, 0.3],
        ):
            rag_service.retrieve_relevant_chunks(
                query="test query",
                patient_id=str(uuid4()),
                db=db,
            )

        query.limit.assert_called_once_with(5)


class TestRAGTool:
    @pytest.fixture
    def rag_tool(self):
        return RAGTool(Mock())

    def test_retrieve_formats_chunks(self, rag_tool):
        request = RAGToolRequest(query="q", patient_id=str(uuid4()), top_k=3)
        rag_result = _rag_result(chunk_text="Formatted chunk", similarity_score=0.91)

        with patch.object(
            rag_tool.rag_service,
            "retrieve_relevant_chunks",
            return_value=SimpleNamespace(results=[rag_result]),
        ) as mock_retrieve:
            response = rag_tool.retrieve(request)

        assert response.chunk_count == 1
        assert response.chunks[0]["chunk_text"] == "Formatted chunk"
        assert response.chunks[0]["similarity"] == 0.91
        mock_retrieve.assert_called_once()
        kwargs = mock_retrieve.call_args.kwargs
        assert kwargs["patient_id"] == request.patient_id
        assert kwargs["top_k"] == request.top_k
        assert kwargs["db"] is rag_tool.db

    def test_retrieve_requires_patient_scope(self, rag_tool):
        request = RAGToolRequest(query="q", patient_id="")
        with patch.object(
            rag_tool.rag_service,
            "retrieve_relevant_chunks",
            side_effect=ValueError("Patient ID is required for authorization"),
        ):
            with pytest.raises(Exception, match="RAG Tool retrieval failed"):
                rag_tool.retrieve(request)

    def test_retrieve_by_client_id_resolves_patient(self, rag_tool):
        patient_id = str(uuid4())
        sentinel = SimpleNamespace(chunk_count=0)

        with patch(
            "app.services.sql_tool.SQLTool.get_patient_by_client_id",
            return_value={"patient_id": patient_id},
        ) as mock_lookup, patch.object(
            rag_tool, "retrieve", return_value=sentinel
        ) as mock_retrieve:
            rag_tool.retrieve_by_client_id(client_id="AYU-000001", query="q")

        mock_lookup.assert_called_once_with("AYU-000001")
        mock_retrieve.assert_called_once()
        request = mock_retrieve.call_args[0][0]
        assert isinstance(request, RAGToolRequest)
        assert request.patient_id == patient_id
        assert request.query == "q"


class TestDocumentChunkMetadata:
    def test_chunk_keeps_uuid_ids_and_metadata(self):
        patient_id = uuid4()
        consultation_id = uuid4()
        chunk = _chunk(
            patient_id=patient_id,
            consultation_id=consultation_id,
            chunk_metadata={"patient_id": str(patient_id), "source": "report.pdf"},
        )

        assert chunk.patient_id == patient_id
        assert chunk.consultation_id == consultation_id
        assert chunk.chunk_metadata["patient_id"] == str(patient_id)
        assert chunk.document_type == "medical_report"


class TestRAGIntegrationEvaluation:
    @pytest.mark.skip(reason="Requires Neon PostgreSQL with pgvector - deferred")
    def test_real_vector_similarity_search(self):
        pass

    @pytest.mark.skip(reason="Requires Neon PostgreSQL with pgvector - deferred")
    def test_cross_patient_leakage_prevention_in_db(self):
        pass
