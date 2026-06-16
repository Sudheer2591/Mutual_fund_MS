"""Vector retrieval with metadata filtering and section boosting."""

from __future__ import annotations

import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb

from app.config import Settings, get_settings
from app.embeddings import embed_query
from app.preprocess import PreprocessedQuery, preprocess_query
from ingestion.index_build import MANIFEST_FILENAME, metadata_to_chunk
from ingestion.models import Chunk, SectionType


@dataclass
class RetrievedChunk:
    """A corpus chunk with retrieval scores."""

    chunk: Chunk
    similarity: float
    section_boost: float
    final_score: float

    @property
    def section(self) -> SectionType:
        return self.chunk.section


class VectorRetriever:
    """ChromaDB-backed retriever with scheme filter and section boost."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._client: chromadb.PersistentClient | None = None
        self._collection: chromadb.Collection | None = None
        self._manifest_mtime: float = 0.0

    @property
    def index_ready(self) -> bool:
        manifest = self.settings.index_data_dir / MANIFEST_FILENAME
        return manifest.is_file()

    def _manifest_path(self) -> Path:
        return Path(self.settings.index_data_dir) / MANIFEST_FILENAME

    def _current_manifest_mtime(self) -> float:
        manifest = self._manifest_path()
        if not manifest.is_file():
            return 0.0
        return manifest.stat().st_mtime

    def _reset_client(self) -> None:
        self._client = None
        self._collection = None
        self._manifest_mtime = 0.0

    def _get_collection(self) -> chromadb.Collection:
        mtime = self._current_manifest_mtime()
        if self._collection is not None and self._manifest_mtime == mtime:
            return self._collection

        self._reset_client()
        index_dir = self.settings.index_data_dir
        if not index_dir.is_dir():
            raise FileNotFoundError(
                f"Vector index not found at {index_dir}. "
                "Run: python ingestion/index_build.py"
            )
        self._client = chromadb.PersistentClient(path=str(index_dir))
        self._collection = self._client.get_collection(
            self.settings.chroma_collection_name
        )
        self._manifest_mtime = mtime
        return self._collection

    def _distance_to_similarity(self, distance: float) -> float:
        """Convert Chroma cosine distance to similarity in [0, 1]."""
        return max(0.0, min(1.0, 1.0 - distance))

    def _apply_section_boost(
        self,
        similarity: float,
        section: str,
        section_hint: SectionType | None,
    ) -> tuple[float, float]:
        boost = (
            self.settings.section_boost
            if section_hint and section == section_hint
            else 0.0
        )
        return boost, similarity + boost

    def search_with_embedding(
        self,
        query_embedding: list[float],
        preprocessed: PreprocessedQuery,
        *,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """Run similarity search using a precomputed query embedding."""
        top_k = top_k or self.settings.top_k
        collection = self._get_collection()

        where: dict[str, Any] | None = None
        if preprocessed.scheme_slug:
            where = {"doc_id": preprocessed.scheme_slug}

        candidate_k = min(
            max(top_k * 3, top_k),
            collection.count() or top_k,
        )

        results = collection.query(
            query_embeddings=[query_embedding],
            n_results=candidate_k,
            where=where,
            include=["documents", "metadatas", "distances"],
        )

        documents = results.get("documents", [[]])[0]
        metadatas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        ranked: list[RetrievedChunk] = []
        for document, metadata, distance in zip(documents, metadatas, distances):
            if metadata is None:
                continue
            similarity = self._distance_to_similarity(float(distance))
            section = str(metadata.get("section", ""))
            section_boost, final_score = self._apply_section_boost(
                similarity,
                section,
                preprocessed.section_hint,
            )
            chunk = metadata_to_chunk(metadata, document.split("\n", 1)[-1])
            ranked.append(
                RetrievedChunk(
                    chunk=chunk,
                    similarity=similarity,
                    section_boost=section_boost,
                    final_score=final_score,
                )
            )

        ranked.sort(
            key=lambda item: (-item.final_score, item.chunk.doc_id, item.chunk.chunk_index)
        )
        return ranked[:top_k]

    def retrieve(
        self,
        question: str,
        *,
        top_k: int | None = None,
        preprocessed: PreprocessedQuery | None = None,
    ) -> list[RetrievedChunk]:
        """Preprocess, embed, and retrieve top-k chunks for a question."""
        preprocessed = preprocessed or preprocess_query(question, self.settings)
        query_embedding = embed_query(
            preprocessed.normalized,
            self.settings.sentence_transformer_model,
        )
        return self.search_with_embedding(
            query_embedding,
            preprocessed,
            top_k=top_k,
        )

    def retrieve_timed(
        self,
        question: str,
        *,
        top_k: int | None = None,
    ) -> tuple[list[RetrievedChunk], float]:
        """Retrieve chunks and return elapsed seconds (includes embedding)."""
        start = time.perf_counter()
        results = self.retrieve(question, top_k=top_k)
        elapsed = time.perf_counter() - start
        return results, elapsed

    def search_timed_with_embedding(
        self,
        query_embedding: list[float],
        preprocessed: PreprocessedQuery,
        *,
        top_k: int | None = None,
    ) -> tuple[list[RetrievedChunk], float]:
        """Search with precomputed embedding; measures vector search only."""
        start = time.perf_counter()
        results = self.search_with_embedding(
            query_embedding,
            preprocessed,
            top_k=top_k,
        )
        elapsed = time.perf_counter() - start
        return results, elapsed


@lru_cache(maxsize=1)
def get_retriever() -> VectorRetriever:
    """Return a cached retriever instance."""
    return VectorRetriever(get_settings())


def invalidate_retriever_caches() -> None:
    """Clear cached retriever instances after an atomic index swap."""
    get_retriever.cache_clear()


def retrieve(
    question: str,
    *,
    top_k: int | None = None,
    settings: Settings | None = None,
) -> list[RetrievedChunk]:
    """Convenience wrapper for one-shot retrieval."""
    retriever = VectorRetriever(settings)
    return retriever.retrieve(question, top_k=top_k)
