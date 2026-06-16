"""Shared embedding utilities for index build and retrieval."""

from __future__ import annotations

from functools import lru_cache

from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=2)
def get_embedding_model(model_name: str) -> SentenceTransformer:
    """Return a cached sentence-transformers model."""
    return SentenceTransformer(model_name)


def embed_texts(texts: list[str], model_name: str) -> list[list[float]]:
    """Embed texts with L2-normalized vectors for cosine similarity."""
    if not texts:
        return []
    model = get_embedding_model(model_name)
    vectors = model.encode(texts, normalize_embeddings=True)
    return vectors.tolist()


def embed_query(text: str, model_name: str) -> list[float]:
    """Embed a single query string."""
    return embed_texts([text], model_name)[0]
