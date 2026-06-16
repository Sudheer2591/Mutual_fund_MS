"""End-to-end ingestion orchestrator for the Groww corpus."""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings, get_settings
from ingestion.chunk import build_chunks, save_processed_chunks
from ingestion.fetch import fetch_and_parse, load_raw_payload
from ingestion.models import CorpusEntry, IngestionLog, UrlIngestionResult


def load_corpus_entries(settings: Settings, slug: str | None = None) -> list[CorpusEntry]:
    manifest = settings.load_corpus_manifest()
    entries = [CorpusEntry.from_dict(item) for item in manifest["entries"]]
    if slug:
        entries = [entry for entry in entries if entry.slug == slug]
        if not entries:
            raise ValueError(f"Slug not found in corpus manifest: {slug}")
    return entries


def ingest_entry(
    entry: CorpusEntry,
    settings: Settings,
    *,
    force: bool = False,
) -> UrlIngestionResult:
    """Fetch, parse, chunk, and persist a single corpus entry."""
    raw_exists = (settings.raw_data_dir / f"{entry.slug}.json").is_file()
    processed_exists = (settings.processed_data_dir / f"{entry.slug}.json").is_file()

    if not force and raw_exists and processed_exists:
        parsed = load_raw_payload(settings.raw_data_dir, entry.slug)
        if parsed is None:
            return UrlIngestionResult(
                slug=entry.slug,
                url=entry.url,
                success=False,
                error="Cached raw payload missing",
            )
    else:
        if not force and raw_exists:
            parsed = load_raw_payload(settings.raw_data_dir, entry.slug)
        else:
            fetch_result = fetch_and_parse(entry, settings)
            if not fetch_result.success or not fetch_result.parsed_data:
                return UrlIngestionResult(
                    slug=entry.slug,
                    url=entry.url,
                    success=False,
                    error=fetch_result.error or "Fetch failed",
                )
            parsed = fetch_result.parsed_data
            time.sleep(settings.fetch_delay_seconds)

    try:
        chunks = build_chunks(entry, parsed)
        save_processed_chunks(settings.processed_data_dir, entry.slug, chunks)
        sections = sorted({chunk.section for chunk in chunks})
        return UrlIngestionResult(
            slug=entry.slug,
            url=entry.url,
            success=True,
            chunk_count=len(chunks),
            sections=sections,
        )
    except Exception as exc:  # noqa: BLE001 - per-URL failure logging
        return UrlIngestionResult(
            slug=entry.slug,
            url=entry.url,
            success=False,
            error=str(exc),
        )


def run_ingestion(
    settings: Settings | None = None,
    *,
    slug: str | None = None,
    force: bool = False,
) -> IngestionLog:
    """Run ingestion for all or one corpus URL."""
    settings = settings or get_settings()
    settings.ensure_data_directories()
    settings.validate_corpus_manifest()

    started_at = datetime.now(timezone.utc).isoformat()
    entries = load_corpus_entries(settings, slug=slug)
    results: list[UrlIngestionResult] = []

    for entry in entries:
        print(f"Ingesting: {entry.name} ({entry.slug})")
        result = ingest_entry(entry, settings, force=force)
        status = "OK" if result.success else "FAIL"
        print(f"  [{status}] chunks={result.chunk_count} sections={result.sections}")
        if result.error:
            print(f"  Error: {result.error}")
        results.append(result)

    successful = [result for result in results if result.success]
    failed = [result for result in results if not result.success]
    total_chunks = sum(result.chunk_count for result in successful)

    log = IngestionLog(
        started_at=started_at,
        completed_at=datetime.now(timezone.utc).isoformat(),
        total_urls=len(results),
        successful_urls=len(successful),
        failed_urls=len(failed),
        total_chunks=total_chunks,
        results=results,
    )

    with settings.ingestion_log_path.open("w", encoding="utf-8") as handle:
        json.dump(log.to_dict(), handle, indent=2, ensure_ascii=False)

    print(
        f"\nIngestion complete: {log.successful_urls}/{log.total_urls} URLs, "
        f"{log.total_chunks} chunks written."
    )
    if log.failed_urls:
        print(f"Failed URLs: {log.failed_urls}")

    return log


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest Groww corpus URLs")
    parser.add_argument(
        "--slug",
        help="Ingest only the given corpus slug (e.g. hdfc-liquid-fund-direct-growth)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-fetch URLs even if cached raw/processed files exist",
    )
    parser.add_argument(
        "--with-index",
        action="store_true",
        help="After ingestion, atomically rebuild the vector index",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    log = run_ingestion(slug=args.slug, force=args.force)
    if args.with_index and log.successful_urls > 0:
        from ingestion.index_build import build_index_atomic

        try:
            manifest = build_index_atomic()
            print(
                f"Index rebuilt: {manifest['chunk_count']} chunks (atomic swap)."
            )
        except Exception as exc:
            print(f"Index rebuild failed: {exc}")
            return 1
    return 0 if log.failed_urls == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
