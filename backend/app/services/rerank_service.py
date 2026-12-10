"""
Rerank Service

Document reranking using Amazon Bedrock Rerank (amazon.rerank-v1:0).
Improves precision of retrieved candidates by scoring each document's
relevance to the query with a dedicated cross-encoder model.

Falls back gracefully: if Bedrock rerank is unavailable or errors,
callers should keep the upstream (RRF) ordering.
"""

import json
import logging
from typing import List, Optional, Tuple

import boto3
from botocore.exceptions import ClientError

from app.core.config import settings

logger = logging.getLogger(__name__)


class RerankService:
    """
    Rerank retrieved document chunks with Amazon Bedrock Rerank.

    The rerank model scores (query, document) pairs and returns the
    most relevant documents first. This is significantly more precise
    than vector similarity alone for grounding LLM responses.
    """

    def __init__(self):
        self.region = settings.AWS_REGION
        self.model_id = settings.BEDROCK_RERANK_MODEL
        self.enabled = settings.RERANK_ENABLED

        self.client = None
        if self.enabled:
            try:
                self.client = boto3.client(
                    "bedrock-agent-runtime",
                    region_name=self.region
                )
            except Exception as e:
                logger.warning(f"Could not initialize Bedrock rerank client: {e}")
                self.client = None

    def is_available(self) -> bool:
        """Check whether the rerank service can be used."""
        return self.enabled and self.client is not None

    def rerank(
        self,
        query: str,
        documents: List[str],
        top_n: Optional[int] = None
    ) -> Optional[List[Tuple[int, float]]]:
        """
        Rerank documents by relevance to the query.

        Args:
            query: The search query
            documents: Candidate document texts (already truncated upstream)
            top_n: Number of top results to return (defaults to len(documents))

        Returns:
            List of (original_index, relevance_score) tuples ordered by
            descending relevance, or None if reranking is unavailable/failed.
        """
        if not self.is_available() or not query or not documents:
            return None

        top_n = top_n or len(documents)
        # Bedrock rerank accepts up to 100 documents per call
        documents = documents[:100]

        # The Rerank API lives on bedrock-agent-runtime (not bedrock-runtime
        # invoke_model). Model is referenced by its foundation-model ARN.
        model_arn = f"arn:aws:bedrock:{self.region}::foundation-model/{self.model_id}"
        payload = {
            "queries": [{"type": "TEXT", "textQuery": {"text": query}}],
            "sources": [
                {
                    "type": "INLINE",
                    "inlineDocumentSource": {
                        "type": "TEXT",
                        "textDocument": {"text": doc},
                    },
                }
                for doc in documents[:100]
            ],
            "rerankingConfiguration": {
                "type": "BEDROCK_RERANKING_MODEL",
                "bedrockRerankingConfiguration": {
                    "modelConfiguration": {"modelArn": model_arn}
                },
            },
        }

        try:
            response = self.client.rerank(**payload)

            results = response.get("results", [])
            ranked = sorted(
                (
                    (int(r["index"]), float(r.get("relevanceScore", 0.0)))
                    for r in results
                    if "index" in r
                ),
                key=lambda x: x[1],
                reverse=True,
            )[:top_n]

            logger.info(
                f"Rerank completed: {len(documents)} candidates -> "
                f"{len(ranked)} results (model={self.model_id})"
            )
            return ranked

        except ClientError as e:
            logger.warning(f"Bedrock rerank ClientError: {e}")
            return None
        except Exception as e:
            logger.warning(f"Bedrock rerank failed, using RRF order: {e}")
            return None


# Singleton instance (boto3 client is reused across requests)
rerank_service = RerankService()
