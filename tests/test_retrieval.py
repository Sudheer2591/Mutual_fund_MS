"""Retrieval smoke tests (Phase 3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import Settings, get_settings
from app.embeddings import embed_query
from app.preprocess import (
    detect_scheme,
    detect_section_hint,
    preprocess_query,
)
from app.retrieval import VectorRetriever, retrieve
from ingestion.index_build import build_index

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def indexed_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Build an isolated vector index once for retrieval tests."""
    settings = Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        data_dir=PROJECT_ROOT / "data",
        raw_data_dir=PROJECT_ROOT / "data" / "raw",
        processed_data_dir=PROJECT_ROOT / "data" / "processed",
        index_data_dir=tmp_path_factory.mktemp("vector_index"),
        corpus_urls_path=PROJECT_ROOT / "data" / "corpus_urls.json",
        ingestion_log_path=PROJECT_ROOT / "data" / "ingestion_log.json",
    )
    if not any(settings.processed_data_dir.glob("*.json")):
        pytest.skip("Processed corpus not available — run ingestion first")
    build_index(settings, force=True)
    return settings


@pytest.fixture
def retriever(indexed_settings: Settings) -> VectorRetriever:
    return VectorRetriever(indexed_settings)


# --- Preprocessing tests ---


def test_preprocess_detects_overnight_scheme() -> None:
    result = preprocess_query("What is the expense ratio of HDFC Overnight Fund?")
    assert result.scheme_slug == "hdfc-overnight-fund-direct-growth"
    assert result.section_hint == "scheme_details"
    assert "expense ratio" in result.normalized


def test_preprocess_detects_mid_cap_manager_intent() -> None:
    result = preprocess_query("Who manages HDFC Mid Cap Fund Direct Growth?")
    assert result.scheme_slug == "hdfc-mid-cap-fund-direct-growth"
    assert result.section_hint == "fund_management"


def test_preprocess_expands_ter_alias() -> None:
    result = preprocess_query("TER of HDFC Liquid Fund")
    assert "expense ratio" in result.normalized
    assert result.scheme_slug == "hdfc-liquid-fund-direct-growth"


def test_preprocess_flexi_cap_alias() -> None:
    slug, name = detect_scheme("expense ratio of HDFC Flexi Cap fund")
    assert slug == "hdfc-equity-fund-direct-growth"
    assert name == "HDFC Flexi Cap Direct Plan Growth"


def test_detect_section_hint_exit_load() -> None:
    assert detect_section_hint("What is the exit load on HDFC Liquid Fund?") == "exit_load_tax"


# --- Index build tests ---


def test_index_build_is_deterministic(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        data_dir=PROJECT_ROOT / "data",
        raw_data_dir=PROJECT_ROOT / "data" / "raw",
        processed_data_dir=PROJECT_ROOT / "data" / "processed",
        index_data_dir=tmp_path / "index",
        corpus_urls_path=PROJECT_ROOT / "data" / "corpus_urls.json",
        ingestion_log_path=PROJECT_ROOT / "data" / "ingestion_log.json",
    )
    if not any(settings.processed_data_dir.glob("*.json")):
        pytest.skip("Processed corpus not available — run ingestion first")

    first = build_index(settings, force=True)
    second = build_index(settings, force=True)
    assert first["chunk_count"] == second["chunk_count"] == 106
    assert first["indexed_ids"] == second["indexed_ids"]


def test_index_manifest_written(indexed_settings: Settings) -> None:
    manifest_path = indexed_settings.index_data_dir / "index_manifest.json"
    assert manifest_path.is_file()


# --- Retrieval smoke tests ---


def test_expense_ratio_overnight_retrieves_scheme_details(retriever: VectorRetriever) -> None:
    results = retriever.retrieve("What is the expense ratio of HDFC Overnight Fund?")
    assert len(results) >= 1
    top = results[0]
    assert top.chunk.doc_id == "hdfc-overnight-fund-direct-growth"
    assert top.chunk.section == "scheme_details"
    assert "expense ratio" in top.chunk.content.lower()


def test_mid_cap_manager_retrieves_fund_management(retriever: VectorRetriever) -> None:
    results = retriever.retrieve("Who manages HDFC Mid Cap Fund?")
    assert len(results) >= 1
    top = results[0]
    assert top.chunk.doc_id == "hdfc-mid-cap-fund-direct-growth"
    assert top.chunk.section == "fund_management"
    assert "fund manager" in top.chunk.content.lower() or "Fund manager" in top.chunk.content


def test_scheme_filter_scopes_results(retriever: VectorRetriever) -> None:
    results = retriever.retrieve("What is the minimum SIP for HDFC Liquid Fund Direct Growth?")
    assert all(
        chunk.chunk.doc_id == "hdfc-liquid-fund-direct-growth"
        for chunk in results
    )


def test_section_boost_prefers_matching_section(retriever: VectorRetriever) -> None:
    results = retriever.retrieve("What is the benchmark of HDFC Overnight Fund Direct Growth?")
    assert results[0].chunk.section == "benchmark_risk"
    assert results[0].section_boost > 0


def test_retrieved_chunks_have_citation_metadata(retriever: VectorRetriever) -> None:
    results = retriever.retrieve("NAV of HDFC Large Cap Fund")
    assert results
    chunk = results[0].chunk
    assert chunk.source_url.startswith("https://groww.in/")
    assert chunk.scheme_name
    assert chunk.last_updated


def test_retrieval_search_latency_under_500ms(retriever: VectorRetriever) -> None:
    """Vector search only — excludes embedding model encode time."""
    preprocessed = preprocess_query("expense ratio of HDFC Overnight Fund")
    embedding = embed_query(
        preprocessed.normalized,
        retriever.settings.sentence_transformer_model,
    )
    _, elapsed = retriever.search_timed_with_embedding(embedding, preprocessed, top_k=5)
    assert elapsed < 0.5, f"Search took {elapsed:.3f}s, expected < 0.5s"


def test_retrieve_convenience_wrapper(indexed_settings: Settings) -> None:
    results = retrieve(
        "exit load on HDFC Liquid Fund Direct Growth",
        top_k=3,
        settings=indexed_settings,
    )
    assert len(results) <= 3
    assert any(r.chunk.section == "exit_load_tax" for r in results)


@pytest.mark.integration
def test_full_retrieval_pipeline_from_repo_index() -> None:
    """Validate retrieval against the committed/built index if present."""
    settings = get_settings()
    manifest = settings.index_data_dir / "index_manifest.json"
    if not manifest.is_file():
        build_index(settings, force=True)

    retriever = VectorRetriever(settings)
    results = retriever.retrieve("Who manages HDFC Mid Cap Fund Direct Growth?", top_k=5)
    assert results[0].chunk.section == "fund_management"
