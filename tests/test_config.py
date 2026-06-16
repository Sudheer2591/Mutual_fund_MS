"""Tests for application configuration (Phase 1)."""

import json
from pathlib import Path

import pytest

from app.config import Settings, get_settings


def test_settings_loads_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings = Settings(_env_file=None)
    assert settings.groq_api_key is None
    assert settings.llm_provider == "groq"
    assert settings.top_k == 5
    assert settings.max_sentences == 3
    assert settings.scheduler_hour == 10


def test_empty_groq_api_key_string_becomes_none() -> None:
    settings = Settings(_env_file=None, groq_api_key="   ")
    assert settings.groq_api_key is None


def test_settings_reads_env_overrides(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOP_K", "7")
    monkeypatch.setenv("MAX_SENTENCES", "2")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key-from-env")
    monkeypatch.setenv("GROQ_MODEL", "llama-3.1-8b-instant")
    settings = Settings(_env_file=None)
    assert settings.top_k == 7
    assert settings.max_sentences == 2
    assert settings.groq_api_key == "test-groq-key-from-env"
    assert settings.groq_model == "llama-3.1-8b-instant"


def test_require_groq_api_key_raises_when_missing() -> None:
    settings = Settings(_env_file=None, groq_api_key=None)
    with pytest.raises(ValueError, match="GROQ_API_KEY"):
        settings.require_groq_api_key()


def test_ensure_data_directories_creates_paths(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        data_dir=tmp_path / "data",
        raw_data_dir=tmp_path / "data" / "raw",
        processed_data_dir=tmp_path / "data" / "processed",
        index_data_dir=tmp_path / "data" / "index",
        index_staging_dir=tmp_path / "data" / "index_staging",
        index_previous_dir=tmp_path / "data" / "index_previous",
    )
    settings.ensure_data_directories()
    assert settings.raw_data_dir.is_dir()
    assert settings.processed_data_dir.is_dir()
    assert settings.index_data_dir.is_dir()
    assert settings.index_staging_dir.is_dir()


def test_corpus_manifest_has_seventeen_unique_urls() -> None:
    get_settings.cache_clear()
    settings = get_settings()
    settings.validate_corpus_manifest()
    manifest = settings.load_corpus_manifest()
    entries = manifest["entries"]
    urls = [entry["url"] for entry in entries]
    assert manifest["total_count"] == 17
    assert len(entries) == 17
    assert len(set(urls)) == 17


def test_corpus_entries_have_required_metadata() -> None:
    settings = get_settings()
    manifest = settings.load_corpus_manifest()
    required_fields = {"id", "type", "name", "slug", "url", "category", "sub_category"}
    for entry in manifest["entries"]:
        assert required_fields.issubset(entry.keys())
        assert entry["url"].startswith("https://groww.in/")


def test_corpus_manifest_json_is_valid() -> None:
    corpus_path = Path(__file__).resolve().parent.parent / "data" / "corpus_urls.json"
    with corpus_path.open(encoding="utf-8") as handle:
        data = json.load(handle)
    assert data["amc"] == "HDFC Mutual Fund"
    assert len(data["entries"]) == 17


def test_rate_limit_defaults() -> None:
    settings = Settings(_env_file=None)
    assert settings.rate_limit_enabled is True
    assert settings.rate_limit_per_minute == 30


def test_load_corpus_manifest_missing_file(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, corpus_urls_path=tmp_path / "missing.json")
    with pytest.raises(FileNotFoundError, match="Corpus manifest not found"):
        settings.load_corpus_manifest()


def test_validate_corpus_manifest_rejects_wrong_count(tmp_path: Path) -> None:
    manifest_path = tmp_path / "corpus_urls.json"
    manifest_path.write_text(
        json.dumps({"entries": [{"url": f"https://groww.in/s-{i}", "id": i} for i in range(16)]}),
        encoding="utf-8",
    )
    settings = Settings(_env_file=None, corpus_urls_path=manifest_path)
    with pytest.raises(ValueError, match="Expected 17 corpus entries"):
        settings.validate_corpus_manifest()


def test_validate_corpus_manifest_rejects_duplicates(tmp_path: Path) -> None:
    entries = [
        {"url": f"https://groww.in/scheme-{index}", "id": index}
        for index in range(1, 17)
    ]
    entries.append({"url": "https://groww.in/scheme-1", "id": 17})
    manifest_path = tmp_path / "corpus_urls.json"
    manifest_path.write_text(json.dumps({"entries": entries}), encoding="utf-8")
    settings = Settings(_env_file=None, corpus_urls_path=manifest_path)
    with pytest.raises(ValueError, match="Duplicate URLs"):
        settings.validate_corpus_manifest()
