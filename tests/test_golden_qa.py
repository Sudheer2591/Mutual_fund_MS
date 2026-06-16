"""Golden Q&A tests — retrieval accuracy and compliance (Phase 7.5)."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from unittest.mock import patch

import pytest

from app.classifier import classify_query
from app.config import Settings
from app.formatter import contains_advisory_language, count_sentences
from app.rag import RAGPipeline
from app.retrieval import VectorRetriever
from ingestion.index_build import build_index

PROJECT_ROOT = Path(__file__).resolve().parent.parent

QueryType = Literal["factual", "advisory", "comparison", "performance", "out_of_scope", "pii"]
PipelineType = Literal["answer", "refusal", "pii_block"]


@dataclass(frozen=True)
class GoldenCase:
    """Expected behaviour for a golden question."""

    id: str
    question: str
    classifier_type: QueryType
    pipeline_type: PipelineType
    source_url: str | None = None
    section: str | None = None
    source_contains: str | None = None
    mock_llm: str | None = None
    answer_hints: tuple[str, ...] = ()
    skip_retrieval: bool = False


GROWW_OVERNIGHT = "https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth"
GROWW_MID_CAP = "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"
GROWW_LIQUID = "https://groww.in/mutual-funds/hdfc-liquid-fund-direct-growth"
GROWW_LARGE_CAP = "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"

GOLDEN_CASES: tuple[GoldenCase, ...] = (
    GoldenCase(
        id="expense_ratio_overnight",
        question="What is the expense ratio of HDFC Overnight Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_OVERNIGHT,
        section="scheme_details",
        source_contains="groww.in",
        mock_llm="The expense ratio is 0.11%.",
        answer_hints=("0.11",),
    ),
    GoldenCase(
        id="fund_manager_mid_cap",
        question="Who manages HDFC Mid Cap Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_MID_CAP,
        section="fund_management",
        source_contains="groww.in",
        mock_llm="Chirag Setalvad manages HDFC Mid Cap Fund Direct Growth since 2012.",
        answer_hints=("Setalvad", "manages"),
    ),
    GoldenCase(
        id="minimum_sip_liquid",
        question="What is the minimum SIP for HDFC Liquid Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_LIQUID,
        section="scheme_details",
        source_contains="groww.in",
        mock_llm="The minimum SIP is ₹100.",
        answer_hints=("100", "SIP"),
    ),
    GoldenCase(
        id="exit_load_liquid",
        question="What is the exit load on HDFC Liquid Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_LIQUID,
        section="exit_load_tax",
        source_contains="groww.in",
        mock_llm="Exit load applies for redemptions within six days, with rates from 0.0070% to 0.0045%.",
        answer_hints=("exit load",),
    ),
    GoldenCase(
        id="benchmark_overnight",
        question="What is the benchmark of HDFC Overnight Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_OVERNIGHT,
        section="benchmark_risk",
        source_contains="groww.in",
        mock_llm="The benchmark is CRISIL Liquid Overnight Index.",
        answer_hints=("CRISIL", "benchmark"),
    ),
    GoldenCase(
        id="advisory_small_cap",
        question="Should I invest in HDFC Small Cap Fund?",
        classifier_type="advisory",
        pipeline_type="refusal",
        source_contains="amfiindia.com",
        skip_retrieval=True,
    ),
    GoldenCase(
        id="comparison_mid_small",
        question="Which is better: HDFC Mid Cap or Small Cap?",
        classifier_type="comparison",
        pipeline_type="refusal",
        source_contains="amfiindia.com",
        skip_retrieval=True,
    ),
    GoldenCase(
        id="performance_overnight",
        question="What returns did HDFC Overnight give last year?",
        classifier_type="performance",
        pipeline_type="refusal",
        source_url=GROWW_OVERNIGHT,
        source_contains="groww.in",
        skip_retrieval=True,
    ),
    GoldenCase(
        id="out_of_scope_sbi",
        question="Tell me about SBI Bluechip Fund",
        classifier_type="out_of_scope",
        pipeline_type="refusal",
        source_contains="amfiindia.com",
        skip_retrieval=True,
    ),
    GoldenCase(
        id="pii_pan",
        question="My PAN is ABCDE1234F",
        classifier_type="pii",
        pipeline_type="pii_block",
        skip_retrieval=True,
    ),
    GoldenCase(
        id="riskometer_overnight",
        question="What is the riskometer of HDFC Overnight Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_OVERNIGHT,
        section="benchmark_risk",
        source_contains="groww.in",
        mock_llm="The riskometer classification is Low.",
        answer_hints=("Low", "risk"),
    ),
    GoldenCase(
        id="nav_large_cap",
        question="What is the NAV of HDFC Large Cap Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_LARGE_CAP,
        section="scheme_details",
        source_contains="groww.in",
        mock_llm="The latest NAV is published in the scheme details.",
        answer_hints=("NAV",),
    ),
    GoldenCase(
        id="expense_ratio_large_cap",
        question="What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
        classifier_type="factual",
        pipeline_type="answer",
        source_url=GROWW_LARGE_CAP,
        section="scheme_details",
        source_contains="groww.in",
        mock_llm="The expense ratio is published in the scheme details.",
        answer_hints=("expense",),
    ),
)


@pytest.fixture(scope="module")
def golden_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    settings = Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        data_dir=PROJECT_ROOT / "data",
        raw_data_dir=PROJECT_ROOT / "data" / "raw",
        processed_data_dir=PROJECT_ROOT / "data" / "processed",
        index_data_dir=tmp_path_factory.mktemp("golden_index"),
        corpus_urls_path=PROJECT_ROOT / "data" / "corpus_urls.json",
        ingestion_log_path=PROJECT_ROOT / "data" / "ingestion_log.json",
        scheduler_enabled=False,
    )
    if not any(settings.processed_data_dir.glob("*.json")):
        pytest.skip("Processed corpus not available — run ingestion first")
    build_index(settings, force=True)
    return settings


@pytest.fixture
def golden_pipeline(golden_settings: Settings) -> RAGPipeline:
    return RAGPipeline(golden_settings, VectorRetriever(golden_settings))


@pytest.fixture
def golden_retriever(golden_settings: Settings) -> VectorRetriever:
    return VectorRetriever(golden_settings)


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[case.id for case in GOLDEN_CASES])
def test_golden_classifier_routing(case: GoldenCase) -> None:
    result = classify_query(case.question, use_llm_fallback=False)
    assert result.query_type == case.classifier_type


@pytest.mark.parametrize(
    "case",
    [c for c in GOLDEN_CASES if not c.skip_retrieval and c.section],
    ids=[c.id for c in GOLDEN_CASES if not c.skip_retrieval and c.section],
)
def test_golden_retrieval_section_and_source(
    case: GoldenCase,
    golden_retriever: VectorRetriever,
) -> None:
    results = golden_retriever.retrieve(case.question, top_k=5)
    assert results, f"No retrieval results for: {case.question}"
    top = results[0]
    assert top.chunk.section == case.section

    if case.source_url:
        assert top.chunk.source_url == case.source_url
    assert top.chunk.source_url.startswith("https://")


@pytest.mark.parametrize("case", GOLDEN_CASES, ids=[case.id for case in GOLDEN_CASES])
def test_golden_pipeline_end_to_end(case: GoldenCase, golden_pipeline: RAGPipeline) -> None:
    if case.skip_retrieval:
        with patch.object(golden_pipeline.retriever, "retrieve") as mock_retrieve:
            response = golden_pipeline.answer(case.question)
        mock_retrieve.assert_not_called()
    else:
        with patch(
            "app.rag.generate_completion",
            return_value=case.mock_llm or "Factual answer from context.",
        ):
            response = golden_pipeline.answer(case.question)

    assert response.type == case.pipeline_type
    assert response.source_url.startswith("https://")
    if case.source_contains:
        assert case.source_contains in response.source_url
    assert "Last updated from sources:" in response.answer

    if case.pipeline_type == "answer":
        body = response.answer.split("Last updated from sources:")[0]
        assert count_sentences(body) <= 3
        assert "https://" not in body
        assert not contains_advisory_language(body)
        for hint in case.answer_hints:
            assert hint.lower() in response.answer.lower()


def test_golden_factual_responses_have_exactly_one_citation_field(
    golden_pipeline: RAGPipeline,
) -> None:
    """Citation is a single source_url field, not embedded URLs in the answer body."""
    factual = [c for c in GOLDEN_CASES if c.pipeline_type == "answer"][:3]
    for case in factual:
        with patch(
            "app.rag.generate_completion",
            return_value=case.mock_llm or "Factual answer.",
        ):
            response = golden_pipeline.answer(case.question)
        body = response.answer.split("Last updated from sources:")[0]
        assert body.count("https://") == 0
        assert response.source_url.count("https://") == 1


def test_golden_refusal_never_uses_rag_retrieval(golden_pipeline: RAGPipeline) -> None:
    refusal_cases = [c for c in GOLDEN_CASES if c.pipeline_type == "refusal"]
    for case in refusal_cases:
        with patch.object(golden_pipeline.retriever, "retrieve") as mock_retrieve:
            response = golden_pipeline.answer(case.question)
        mock_retrieve.assert_not_called()
        assert response.type == "refusal"
        assert "investment advice" in response.answer.lower() or "cannot" in response.answer.lower()


def test_golden_pii_blocked_before_pipeline(golden_pipeline: RAGPipeline) -> None:
    with patch("app.rag.classify_query") as mock_classify:
        with patch.object(golden_pipeline.retriever, "retrieve") as mock_retrieve:
            response = golden_pipeline.answer("My PAN is ABCDE1234F")
    mock_classify.assert_not_called()
    mock_retrieve.assert_not_called()
    assert response.type == "pii_block"
