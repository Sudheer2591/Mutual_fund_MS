"""Tests for ingestion pipeline (Phase 2)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.config import Settings, get_settings
from ingestion.chunk import build_chunks, load_all_processed_chunks, save_processed_chunks
from ingestion.fetch import extract_next_data, html_to_text, parse_amc_payload, parse_scheme_payload
from ingestion.models import CorpusEntry
from ingestion.run_ingestion import ingest_entry, run_ingestion


SCHEME_PARSED = {
    "page_type": "scheme",
    "scheme_name": "HDFC Overnight Fund Direct Growth",
    "fund_house": "HDFC Mutual Fund",
    "category": "Debt",
    "sub_category": "Overnight",
    "nav": 4034.46,
    "nav_date": "14-Jun-2026",
    "aum": 10587.19,
    "expense_ratio": 0.11,
    "min_investment_amount": 100,
    "mini_additional_investment": 100,
    "min_sip_investment": 100,
    "exit_load": "Nil",
    "stamp_duty": "0.005% (from July 1st, 2020)",
    "tax_implication": "Returns are taxed as per your Income Tax slab.",
    "benchmark": "CRISIL Liquid Overnight Index",
    "risk": "Low",
    "investment_objective": "The scheme seeks to generate returns by investing in debt and money market instruments with overnight maturity.",
    "fund_manager_details": [
        {
            "person_name": "Swapnil Jangam",
            "date_from": "2025-02-28T18:30:00.000Z",
            "education": "Mr. Jangam has done B.Com, CA and CFA Level III.",
            "experience": "Prior to Joining HDFC Mutual Fund, he has worked with M.P. Chitale and Co. and EY.",
            "funds_managed": [
                {"scheme_name": "HDFC Liquid Direct Plan Growth"},
                {"scheme_name": "HDFC Overnight Fund Direct Growth"},
            ],
        }
    ],
    "holdings": [
        {
            "company_name": "Reverse Repo",
            "sector_name": "Unspecified",
            "instrument_name": "Reverse Repo",
            "corpus_per": 58.29,
        }
    ],
}

AMC_PARSED = {
    "page_type": "amc",
    "fund_house": "HDFC Mutual Fund",
    "total_aum": "934237.7677",
    "incorporation_date": "1999-12-10T00:00",
    "rank": 2,
    "address": "HDFC House, Mumbai",
    "ceo": "Navneet Munot",
    "cio": "Chirag Setalvad",
    "scheme_count": 84,
    "overview_text": "HDFC Mutual Fund is one of the largest AMCs in India.",
}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        project_root=tmp_path,
        data_dir=tmp_path / "data",
        raw_data_dir=tmp_path / "data" / "raw",
        processed_data_dir=tmp_path / "data" / "processed",
        index_data_dir=tmp_path / "data" / "index",
        corpus_urls_path=Path(__file__).resolve().parent.parent / "data" / "corpus_urls.json",
        ingestion_log_path=tmp_path / "data" / "ingestion_log.json",
    )


@pytest.fixture
def scheme_entry() -> CorpusEntry:
    return CorpusEntry(
        id=16,
        type="scheme",
        name="HDFC Overnight Fund Direct Growth",
        slug="hdfc-overnight-fund-direct-growth",
        url="https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        category="Debt",
        sub_category="Overnight",
    )


def test_parse_scheme_payload_maps_core_fields() -> None:
    parsed = parse_scheme_payload(
        {
            "scheme_name": "HDFC Liquid Fund Direct Growth",
            "fund_house": "HDFC Mutual Fund",
            "category": "Debt",
            "sub_category": "Liquid",
            "nav": 1000,
            "nav_date": "14-Jun-2026",
            "expense_ratio": 0.2,
            "category_info": {"tax_impact": "Tax applies"},
            "fund_manager_details": [],
            "holdings": [],
        }
    )
    assert parsed["page_type"] == "scheme"
    assert parsed["tax_implication"] == "Tax applies"


def test_build_scheme_chunks_include_required_sections(scheme_entry: CorpusEntry) -> None:
    chunks = build_chunks(scheme_entry, SCHEME_PARSED)
    sections = {chunk.section for chunk in chunks}
    assert "scheme_details" in sections
    assert "fund_management" in sections
    assert "exit_load_tax" in sections
    assert "benchmark_risk" in sections
    assert "holdings" in sections


def test_chunk_metadata_is_complete(scheme_entry: CorpusEntry) -> None:
    chunks = build_chunks(scheme_entry, SCHEME_PARSED)
    for chunk in chunks:
        assert chunk.doc_id == scheme_entry.slug
        assert chunk.source_url == scheme_entry.url
        assert chunk.scheme_name
        assert chunk.section
        assert chunk.last_updated
        assert chunk.content


def test_fund_management_chunk_contains_manager_details(scheme_entry: CorpusEntry) -> None:
    chunks = build_chunks(scheme_entry, SCHEME_PARSED)
    manager_chunks = [chunk for chunk in chunks if chunk.section == "fund_management"]
    assert len(manager_chunks) == 1
    assert "Swapnil Jangam" in manager_chunks[0].content
    assert "HDFC Liquid Direct Plan Growth" in manager_chunks[0].content


def test_build_amc_overview_chunk() -> None:
    from datetime import date

    entry = CorpusEntry(
        id=17,
        type="amc",
        name="HDFC Mutual Fund (AMC)",
        slug="hdfc-mutual-funds",
        url="https://groww.in/mutual-funds/amc/hdfc-mutual-funds",
        category="AMC",
        sub_category="Overview",
    )
    chunks = build_chunks(entry, AMC_PARSED)
    assert len(chunks) == 1
    assert chunks[0].section == "amc_overview"
    assert "934" in chunks[0].content
    assert chunks[0].last_updated == date.today().isoformat()


def test_html_to_text_strips_tags() -> None:
    text = html_to_text("<p>HDFC <strong>Mutual Fund</strong></p>")
    assert "HDFC Mutual Fund" in text


def test_html_to_text_preserves_paragraph_breaks() -> None:
    text = html_to_text("<p>First paragraph.</p><p>Second paragraph.</p>")
    assert "First paragraph." in text
    assert "Second paragraph." in text
    assert "\n" in text


def test_ingest_entry_with_mocked_fetch(settings: Settings, scheme_entry: CorpusEntry) -> None:
    settings.ensure_data_directories()

    class MockFetchResult:
        success = True
        parsed_data = SCHEME_PARSED
        error = None

    with patch("ingestion.run_ingestion.fetch_and_parse", return_value=MockFetchResult()):
        result = ingest_entry(scheme_entry, settings, force=True)

    assert result.success
    assert result.chunk_count >= 4
    assert "fund_management" in result.sections
    assert (settings.processed_data_dir / f"{scheme_entry.slug}.json").is_file()


def test_run_ingestion_writes_log(settings: Settings) -> None:
    settings.ensure_data_directories()
    entry = CorpusEntry(
        id=16,
        type="scheme",
        name="HDFC Overnight Fund Direct Growth",
        slug="hdfc-overnight-fund-direct-growth",
        url="https://groww.in/mutual-funds/hdfc-overnight-fund-direct-growth",
        category="Debt",
        sub_category="Overnight",
    )

    class MockFetchResult:
        success = True
        parsed_data = SCHEME_PARSED
        error = None

    with patch("ingestion.run_ingestion.load_corpus_entries", return_value=[entry]):
        with patch("ingestion.run_ingestion.fetch_and_parse", return_value=MockFetchResult()):
            log = run_ingestion(settings, force=True)

    assert log.successful_urls == 1
    assert log.total_chunks >= 4
    assert settings.ingestion_log_path.is_file()


@pytest.mark.integration
def test_live_fetch_single_groww_url() -> None:
    """Optional live test against Groww — requires network."""
    settings = get_settings()
    entries = settings.load_corpus_manifest()["entries"]
    overnight = next(item for item in entries if item["slug"] == "hdfc-overnight-fund-direct-growth")
    entry = CorpusEntry.from_dict(overnight)
    result = ingest_entry(entry, settings, force=True)
    assert result.success, result.error
    assert result.chunk_count >= 4
    assert "fund_management" in result.sections


def test_processed_corpus_from_repo_if_present() -> None:
    """When full ingestion has been run, validate chunk contract across corpus."""
    processed_dir = Path(__file__).resolve().parent.parent / "data" / "processed"
    if not any(processed_dir.glob("*.json")):
        pytest.skip("Processed corpus not generated yet")

    chunks = load_all_processed_chunks(processed_dir)
    assert len(chunks) >= 50
    required = {
        "doc_id",
        "source_url",
        "scheme_name",
        "section",
        "category",
        "last_updated",
        "content",
    }
    for chunk in chunks:
        payload = chunk.to_dict()
        assert required.issubset(payload.keys())

    slugs = {path.stem for path in processed_dir.glob("*.json")}
    assert len(slugs) == 17

    fund_management_slugs = {
        path.stem
        for path in processed_dir.glob("*.json")
        if "fund_management"
        in json.loads(path.read_text(encoding="utf-8")).get("sections", [])
    }
    assert len(fund_management_slugs) >= 15


def test_all_seventeen_corpus_urls_have_processed_files() -> None:
    """Phase 7.7 — every manifest URL must produce a processed chunk file."""
    settings = Settings(_env_file=None)
    manifest = settings.load_corpus_manifest()
    processed_dir = Path(__file__).resolve().parent.parent / "data" / "processed"
    if not processed_dir.is_dir():
        pytest.skip("Processed directory not present")

    missing: list[str] = []
    invalid: list[str] = []
    for entry in manifest["entries"]:
        slug = entry["slug"]
        path = processed_dir / f"{slug}.json"
        if not path.is_file():
            missing.append(slug)
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        if payload.get("chunk_count", 0) < 1:
            invalid.append(slug)

    assert not missing, f"Missing processed files for: {missing}"
    assert not invalid, f"Empty chunk files for: {invalid}"
