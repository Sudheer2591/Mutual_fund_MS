"""Tests for daily scheduler and atomic index swap (Phase 6)."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from app.config import Settings
from ingestion.index_build import MANIFEST_FILENAME, atomic_swap_index, build_index_atomic
from ingestion.models import Chunk
from ingestion.scheduler import (
    JOB_ID,
    create_scheduler,
    run_pipeline,
    scheduler_status,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def pipeline_settings(tmp_path: Path) -> Settings:
    processed = tmp_path / "processed"
    processed.mkdir()
    sample = {
        "slug": "test-scheme",
        "chunk_count": 1,
        "sections": ["scheme_details"],
        "chunks": [
            Chunk(
                doc_id="test-scheme",
                source_url="https://groww.in/mutual-funds/test-scheme",
                scheme_name="Test Scheme",
                amc="HDFC Mutual Fund",
                category="Debt",
                sub_category="Liquid",
                section="scheme_details",
                content="Expense ratio: 0.11%",
                last_updated="2026-06-14",
                chunk_index=0,
            ).to_dict()
        ],
    }
    with (processed / "test-scheme.json").open("w", encoding="utf-8") as handle:
        json.dump(sample, handle)

    return Settings(
        _env_file=None,
        project_root=PROJECT_ROOT,
        data_dir=tmp_path,
        raw_data_dir=tmp_path / "raw",
        processed_data_dir=processed,
        index_data_dir=tmp_path / "index",
        index_staging_dir=tmp_path / "index_staging",
        index_previous_dir=tmp_path / "index_previous",
        corpus_urls_path=PROJECT_ROOT / "data" / "corpus_urls.json",
        ingestion_log_path=tmp_path / "ingestion_log.json",
        scheduler_enabled=False,
    )


def test_scheduler_status_returns_config() -> None:
    status = scheduler_status(
        Settings(_env_file=None, scheduler_hour=2, scheduler_minute=30)
    )
    assert status["enabled"] is True
    assert status["hour"] == 2
    assert status["minute"] == 30
    assert status["timezone"] == "Asia/Kolkata"
    assert status["job_id"] == JOB_ID


def test_create_scheduler_registers_daily_job(pipeline_settings: Settings) -> None:
    scheduler = create_scheduler(pipeline_settings)
    job = scheduler.get_job(JOB_ID)
    assert job is not None
    assert job.name == "Daily corpus refresh"


def test_start_scheduler_skips_when_lock_held(pipeline_settings: Settings) -> None:
    pipeline_settings.ensure_data_directories()
    lock_path = pipeline_settings.data_dir / ".scheduler.lock"
    lock_path.write_text("999999", encoding="utf-8")

    import fcntl

    with lock_path.open("r+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        from ingestion.scheduler import start_scheduler

        assert start_scheduler(pipeline_settings) is None


def test_atomic_swap_promotes_staging(pipeline_settings: Settings) -> None:
    live = pipeline_settings.index_data_dir
    staging = pipeline_settings.index_staging_dir
    staging.mkdir(parents=True)
    live.mkdir(parents=True)

    manifest = {"built_at": "2026-06-15T00:00:00+00:00", "chunk_count": 1}
    with (staging / MANIFEST_FILENAME).open("w", encoding="utf-8") as handle:
        json.dump(manifest, handle)
    with (live / "old.txt").open("w", encoding="utf-8") as handle:
        handle.write("old index")

    atomic_swap_index(pipeline_settings)

    assert (live / MANIFEST_FILENAME).is_file()
    assert not (staging / MANIFEST_FILENAME).exists()
    assert pipeline_settings.index_previous_dir.is_dir()
    assert (pipeline_settings.index_previous_dir / "old.txt").is_file()


@patch(
    "ingestion.index_build.embed_texts",
    side_effect=lambda texts, _model: [[0.0] * 384 for _ in texts],
)
def test_build_index_atomic_swaps_on_success(
    mock_embed: object,
    pipeline_settings: Settings,
) -> None:
    manifest = build_index_atomic(pipeline_settings)
    assert manifest["atomic_swap"] is True
    assert (pipeline_settings.index_data_dir / MANIFEST_FILENAME).is_file()
    assert manifest["chunk_count"] == 1


@patch("ingestion.scheduler.build_index_atomic")
@patch("ingestion.scheduler.run_ingestion")
def test_run_pipeline_writes_extended_log(
    mock_ingest: object,
    mock_index: object,
    pipeline_settings: Settings,
) -> None:
    from ingestion.models import IngestionLog, UrlIngestionResult

    mock_ingest.return_value = IngestionLog(
        started_at="2026-06-15T00:00:00+00:00",
        completed_at="2026-06-15T00:01:00+00:00",
        total_urls=1,
        successful_urls=1,
        failed_urls=0,
        total_chunks=5,
        results=[
            UrlIngestionResult(
                slug="test",
                url="https://example.com",
                success=True,
                chunk_count=5,
            )
        ],
    )
    mock_index.return_value = {
        "chunk_count": 5,
        "built_at": "2026-06-15T00:02:00+00:00",
        "atomic_swap": True,
    }

    log = run_pipeline(pipeline_settings, force=True, trigger="manual")
    assert log.index_build is not None
    assert log.index_build.success is True
    assert log.trigger == "manual"

    with pipeline_settings.ingestion_log_path.open(encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["trigger"] == "manual"
    assert payload["index_build"]["success"] is True
    assert payload["successful_urls"] == 1


@patch("ingestion.scheduler.build_index_atomic")
@patch("ingestion.scheduler.run_ingestion")
def test_run_pipeline_skips_index_when_all_urls_fail(
    mock_ingest: object,
    mock_index: object,
    pipeline_settings: Settings,
) -> None:
    from ingestion.models import IngestionLog

    mock_ingest.return_value = IngestionLog(
        started_at="2026-06-15T00:00:00+00:00",
        completed_at="2026-06-15T00:01:00+00:00",
        total_urls=1,
        successful_urls=0,
        failed_urls=1,
        total_chunks=0,
        results=[],
    )

    log = run_pipeline(pipeline_settings, force=True, trigger="scheduler")
    mock_index.assert_not_called()
    assert log.index_build is not None
    assert log.index_build.success is False
    assert "Skipped" in (log.index_build.error or "")


@patch(
    "ingestion.scheduler.build_index_atomic",
    side_effect=RuntimeError("embed fail"),
)
@patch("ingestion.scheduler.run_ingestion")
def test_run_pipeline_retains_index_on_build_failure(
    mock_ingest: object,
    mock_index: object,
    pipeline_settings: Settings,
) -> None:
    from ingestion.models import IngestionLog, UrlIngestionResult

    mock_ingest.return_value = IngestionLog(
        started_at="2026-06-15T00:00:00+00:00",
        completed_at="2026-06-15T00:01:00+00:00",
        total_urls=1,
        successful_urls=1,
        failed_urls=0,
        total_chunks=5,
        results=[
            UrlIngestionResult(
                slug="test",
                url="https://example.com",
                success=True,
                chunk_count=5,
            )
        ],
    )

    log = run_pipeline(pipeline_settings, force=True, trigger="scheduler")
    assert log.index_build is not None
    assert log.index_build.success is False
    assert "embed fail" in (log.index_build.error or "")
