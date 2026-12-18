"""Modular OpenAI embedding generation and cosine similarity service."""

import math
from dataclasses import dataclass
from typing import Optional

import openai
from openai import OpenAI

from backend.app.core.config import Settings
from backend.app.core.exceptions import ConfigurationError, LLMServiceError
from backend.app.core.logging import get_logger

logger = get_logger("services.embedding")


@dataclass
class SemanticMatchResult:
    """Best semantic match found between a query term and candidate items."""

    matched_item: Optional[str]
    similarity_score: float
    match_type: str  # "semantic", "weak_semantic", or "missing"


def cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    """Compute cosine similarity in [0.0, 1.0] (clamped) between two embedding vectors."""
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0

    dot_product = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0

    raw = dot_product / (norm_a * norm_b)
    return max(0.0, min(1.0, float(raw)))


def generate_embeddings(
    texts: list[str],
    settings: Settings,
    client: Optional[OpenAI] = None,
) -> list[list[float]]:
    """Generate OpenAI embeddings for a list of non-empty text strings."""
    cleaned_texts = [t.strip() for t in texts if t and t.strip()]
    if not cleaned_texts:
        return []

    if client is None:
        if not settings.is_openai_configured:
            raise ConfigurationError(
                "OPENAI_API_KEY is not configured. Add a valid key in .env to generate embeddings."
            )
        client = OpenAI(api_key=settings.openai_api_key)

    try:
        response = client.embeddings.create(
            model=settings.openai_embedding_model,
            input=cleaned_texts,
        )
        return [item.embedding for item in response.data]
    except openai.RateLimitError as exc:
        logger.warning("OpenAI rate limit error during embeddings: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI rate limit exceeded while generating embeddings. Please retry shortly.",
            status_code=429,
        ) from exc
    except openai.AuthenticationError as exc:
        logger.error("OpenAI authentication error during embeddings: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "OpenAI authentication failed. Please verify your OPENAI_API_KEY.",
            status_code=401,
        ) from exc
    except (openai.APIConnectionError, openai.APITimeoutError) as exc:
        logger.error("OpenAI connection error during embeddings: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unable to reach OpenAI Embeddings API. Please check your network and try again.",
            status_code=503,
        ) from exc
    except openai.APIStatusError as exc:
        logger.error("OpenAI Embeddings status error (%s)", exc.status_code)
        raise LLMServiceError(
            f"OpenAI Embeddings API returned status {exc.status_code}.",
            status_code=502,
        ) from exc
    except Exception as exc:
        logger.error("Unexpected error generating embeddings: %s", exc.__class__.__name__)
        raise LLMServiceError(
            "Unexpected error while generating semantic embeddings.",
            status_code=502,
        ) from exc


def find_best_semantic_match(
    query_embedding: list[float],
    candidate_items: list[str],
    candidate_embeddings: list[list[float]],
    strong_threshold: float,
    weak_threshold: float,
) -> SemanticMatchResult:
    """Find the closest candidate item to a query embedding using configurable thresholds."""
    if not query_embedding or not candidate_items or not candidate_embeddings:
        return SemanticMatchResult(matched_item=None, similarity_score=0.0, match_type="missing")

    best_item: Optional[str] = None
    best_score = 0.0

    for item, emb in zip(candidate_items, candidate_embeddings):
        score = cosine_similarity(query_embedding, emb)
        if score > best_score:
            best_score = score
            best_item = item

    rounded_score = round(best_score, 4)
    if rounded_score >= strong_threshold:
        return SemanticMatchResult(
            matched_item=best_item,
            similarity_score=rounded_score,
            match_type="semantic",
        )
    if rounded_score >= weak_threshold:
        return SemanticMatchResult(
            matched_item=best_item,
            similarity_score=rounded_score,
            match_type="weak_semantic",
        )
    return SemanticMatchResult(
        matched_item=None,
        similarity_score=rounded_score,
        match_type="missing",
    )
