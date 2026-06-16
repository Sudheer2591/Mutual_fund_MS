"""Integration tests for RAG pipeline (Phase 4)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from app.config import Settings
from app.rag import RAGPipeline
from app.retrieval import VectorRetriever
from ingestion.index_build import build_index

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def rag_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    settings = Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        data_dir=PROJECT_ROOT / "data",
        raw_data_dir=PROJECT_ROOT / "data" / "raw",
        processed_data_dir=PROJECT_ROOT / "data" / "processed",
        index_data_dir=tmp_path_factory.mktemp("rag_index"),
        corpus_urls_path=PROJECT_ROOT / "data" / "corpus_urls.json",
        ingestion_log_path=PROJECT_ROOT / "data" / "ingestion_log.json",
    )
    if not any(settings.processed_data_dir.glob("*.json")):
        pytest.skip("Processed corpus not available")
    build_index(settings, force=True)
    return settings


@pytest.fixture
def pipeline(rag_settings: Settings) -> RAGPipeline:
    return RAGPipeline(rag_settings, VectorRetriever(rag_settings))


def test_advisory_returns_refusal_without_retrieval(pipeline: RAGPipeline) -> None:
    with patch.object(pipeline.retriever, "retrieve") as mock_retrieve:
        response = pipeline.answer("Should I invest in HDFC Small Cap?")
    mock_retrieve.assert_not_called()
    assert response.type == "refusal"
    assert "investment advice" in response.answer.lower()
    assert response.source_url.startswith("https://")


def test_pii_blocked_before_classification(pipeline: RAGPipeline) -> None:
    with patch("app.rag.classify_query") as mock_classify:
        response = pipeline.answer("My PAN is ABCDE1234F")
    mock_classify.assert_not_called()
    assert response.type == "pii_block"
    assert "privacy" in response.answer.lower()


def test_factual_answer_has_footer_and_source(pipeline: RAGPipeline) -> None:
    with patch(
        "app.rag.generate_completion",
        return_value="The expense ratio is 0.11%.",
    ):
        response = pipeline.answer(
            "What is the expense ratio of HDFC Overnight Fund Direct Growth?"
        )
    assert response.type == "answer"
    assert "Last updated from sources:" in response.answer
    assert response.source_url == (
        "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth"
    )
    assert "https://" not in response.answer.split("Last updated")[0]


def test_factual_answer_max_three_sentences(pipeline: RAGPipeline) -> None:
    verbose = "One fact. Two fact. Three fact. Four fact. Five fact."
    with patch("app.rag.generate_completion", return_value=verbose):
        response = pipeline.answer(
            "What is the minimum SIP for HDFC Liquid Fund Direct Growth?"
        )
    body = response.answer.split("Last updated from sources:")[0].strip()
    assert body.count(".") <= 3


def test_performance_query_returns_link_only_refusal(pipeline: RAGPipeline) -> None:
    with patch.object(pipeline.retriever, "retrieve") as mock_retrieve:
        response = pipeline.answer(
            "What returns did HDFC Overnight give last year?"
        )
    mock_retrieve.assert_not_called()
    assert response.type == "refusal"
    assert "hdfc-overnight-fund-direct-growth" in response.source_url


def test_out_of_scope_other_amc_refusal(pipeline: RAGPipeline) -> None:
    with patch.object(pipeline.retriever, "retrieve") as mock_retrieve:
        response = pipeline.answer("Tell me about SBI Bluechip Fund")
    mock_retrieve.assert_not_called()
    assert response.type == "refusal"
    assert "hdfc" in response.answer.lower()


def test_advisory_language_in_generation_triggers_refusal(pipeline: RAGPipeline) -> None:
    with patch(
        "app.rag.generate_completion",
        return_value="This is a good fund for parking money.",
    ):
        response = pipeline.answer(
            "What is the expense ratio of HDFC Overnight Fund Direct Growth?"
        )
    assert response.type == "refusal"
