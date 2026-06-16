"""RAG orchestrator — classify, retrieve, generate, and format responses."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from app.classifier import QueryType, classify_query
from app.config import Settings, get_settings
from app.formatter import (
    FormattedResponse,
    format_response,
    load_footer_date,
    validate_generated_answer,
)
from app.llm import generate_completion
from app.pii import contains_pii
from app.preprocess import preprocess_query
from app.refusal import (
    build_not_found_answer,
    build_performance_link_answer,
    build_pii_block_answer,
    build_refusal_answer,
    default_last_updated,
    refusal_source_url,
)
from app.retrieval import RetrievedChunk, VectorRetriever

logger = logging.getLogger(__name__)

ResponseType = Literal["answer", "refusal", "pii_block", "not_found", "error"]


@dataclass
class ChatResponse:
    answer: str
    source_url: str
    last_updated: str
    type: ResponseType

    @classmethod
    def from_formatted(cls, formatted: FormattedResponse) -> ChatResponse:
        return cls(
            answer=formatted.answer,
            source_url=formatted.source_url,
            last_updated=formatted.last_updated,
            type=formatted.type,
        )


REFUSAL_TYPES: set[QueryType] = {
    "advisory",
    "comparison",
    "out_of_scope",
    "greeting",
    "unclear",
}


@lru_cache(maxsize=1)
def _load_system_prompt(prompts_dir: str) -> str:
    return (Path(prompts_dir) / "system.txt").read_text(encoding="utf-8").strip()


def _dedupe_chunks(chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
    seen: set[tuple[str, int]] = set()
    unique: list[RetrievedChunk] = []
    for item in chunks:
        key = (item.chunk.doc_id, item.chunk.chunk_index)
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    return unique


def _build_context(chunks: list[RetrievedChunk]) -> str:
    parts: list[str] = []
    for index, item in enumerate(chunks, start=1):
        chunk = item.chunk
        parts.append(
            f"[Source {index} | {chunk.section} | {chunk.scheme_name}]\n{chunk.content}"
        )
    return "\n\n".join(parts)


def _primary_source_url(chunks: list[RetrievedChunk]) -> str:
    return chunks[0].chunk.source_url


def _build_generation_prompt(question: str, chunks: list[RetrievedChunk]) -> str:
    return (
        f"Context:\n{_build_context(chunks)}\n\n"
        f"Question: {question}\n\n"
        "Answer in at most 3 sentences using only the context above."
    )


def _handle_refusal(
    query_type: QueryType,
    question: str,
    settings: Settings,
) -> ChatResponse:
    if query_type == "performance":
        body, source_url = build_performance_link_answer(question, settings)
        formatted = format_response(
            body,
            source_url,
            default_last_updated(),
            "refusal",
            settings,
        )
        return ChatResponse.from_formatted(formatted)

    body = build_refusal_answer(query_type, question)
    formatted = format_response(
        body,
        refusal_source_url(query_type),
        default_last_updated(),
        "refusal",
        settings,
    )
    return ChatResponse.from_formatted(formatted)


def _handle_pii_block(settings: Settings) -> ChatResponse:
    formatted = format_response(
        build_pii_block_answer(),
        refusal_source_url("out_of_scope"),
        default_last_updated(),
        "pii_block",
        settings,
    )
    return ChatResponse.from_formatted(formatted)


def _handle_not_found(
    scheme_name: str | None,
    source_url: str,
    last_updated: str,
    settings: Settings,
) -> ChatResponse:
    formatted = format_response(
        build_not_found_answer(scheme_name),
        source_url,
        last_updated,
        "not_found",
        settings,
    )
    return ChatResponse.from_formatted(formatted)


def _generate_grounded_answer(
    question: str,
    chunks: list[RetrievedChunk],
    settings: Settings,
) -> str:
    system_prompt = _load_system_prompt(str(settings.prompts_dir))
    user_prompt = _build_generation_prompt(question, chunks)
    return generate_completion(system_prompt, user_prompt, settings)


class RAGPipeline:
    """End-to-end facts-only RAG pipeline."""

    def __init__(
        self,
        settings: Settings | None = None,
        retriever: VectorRetriever | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.retriever = retriever or VectorRetriever(self.settings)

    def answer(self, question: str) -> ChatResponse:
        """Process a user question and return a formatted chat response."""
        text = question.strip()
        if not text:
            return _handle_refusal("unclear", text, self.settings)

        if contains_pii(text):
            return _handle_pii_block(self.settings)

        classification = classify_query(text, self.settings, use_llm_fallback=False)
        if classification.query_type in REFUSAL_TYPES:
            return _handle_refusal(classification.query_type, text, self.settings)
        if classification.query_type == "performance":
            return _handle_refusal("performance", text, self.settings)
        if classification.query_type == "pii":
            return _handle_pii_block(self.settings)

        if not self.retriever.index_ready:
            formatted = format_response(
                "The knowledge base is still initializing. Please try again shortly.",
                refusal_source_url("out_of_scope"),
                default_last_updated(),
                "error",
                self.settings,
            )
            return ChatResponse.from_formatted(formatted)

        preprocessed = preprocess_query(text, self.settings)
        retrieved = _dedupe_chunks(self.retriever.retrieve(text, preprocessed=preprocessed))
        if not retrieved:
            return _handle_not_found(
                preprocessed.scheme_name,
                refusal_source_url("out_of_scope"),
                default_last_updated(),
                self.settings,
            )

        top_score = retrieved[0].final_score
        if top_score < self.settings.retrieval_score_threshold:
            fallback_url = _primary_source_url(retrieved)
            fallback_date = load_footer_date(
                [item.chunk.last_updated for item in retrieved],
                default_last_updated(),
            )
            return _handle_not_found(
                preprocessed.scheme_name,
                fallback_url,
                fallback_date,
                self.settings,
            )

        try:
            draft = _generate_grounded_answer(text, retrieved[: self.settings.top_k], self.settings)
        except Exception as exc:
            logger.exception("LLM generation failed: %s", exc)
            formatted = format_response(
                "Unable to generate a response right now. Please try again.",
                refusal_source_url("out_of_scope"),
                default_last_updated(),
                "error",
                self.settings,
            )
            return ChatResponse.from_formatted(formatted)

        valid, reason = validate_generated_answer(draft, self.settings)
        if not valid:
            if reason == "advisory_language":
                return _handle_refusal("advisory", text, self.settings)
            source_url = _primary_source_url(retrieved)
            last_updated = load_footer_date(
                [item.chunk.last_updated for item in retrieved],
                default_last_updated(),
            )
            return _handle_not_found(preprocessed.scheme_name, source_url, last_updated, self.settings)

        if "could not find that information" in draft.lower():
            return _handle_not_found(
                preprocessed.scheme_name,
                _primary_source_url(retrieved),
                load_footer_date([item.chunk.last_updated for item in retrieved]),
                self.settings,
            )

        source_url = _primary_source_url(retrieved)
        last_updated = load_footer_date(
            [item.chunk.last_updated for item in retrieved],
            default_last_updated(),
        )
        formatted = format_response(
            draft,
            source_url,
            last_updated,
            "answer",
            self.settings,
        )
        return ChatResponse.from_formatted(formatted)


@lru_cache(maxsize=1)
def get_rag_pipeline() -> RAGPipeline:
    return RAGPipeline(get_settings())


def invalidate_rag_pipeline_cache() -> None:
    """Clear cached RAG pipeline after an atomic index swap."""
    get_rag_pipeline.cache_clear()


def answer_query(question: str, settings: Settings | None = None) -> ChatResponse:
    """Convenience wrapper for answering a question."""
    pipeline = RAGPipeline(settings)
    return pipeline.answer(question)
