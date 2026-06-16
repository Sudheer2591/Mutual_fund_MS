"""Daily scheduler for corpus ingestion and atomic index rebuild (Phase 6)."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

try:
    import fcntl
except ImportError:  # pragma: no cover - Windows dev environments
    fcntl = None  # type: ignore[assignment]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.config import Settings, get_settings
from ingestion.index_build import build_index_atomic
from ingestion.models import IndexBuildResult, PipelineRunLog
from ingestion.run_ingestion import run_ingestion

if TYPE_CHECKING:
    from apscheduler.schedulers.background import BackgroundScheduler

logger = logging.getLogger(__name__)

JOB_ID = "daily_corpus_refresh"
_scheduler_lock_handle = None


def _try_acquire_scheduler_lock(settings: Settings) -> bool:
    """Ensure only one API worker starts the embedded scheduler."""
    global _scheduler_lock_handle
    if fcntl is None:
        return True

    lock_path = settings.data_dir / ".scheduler.lock"
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    try:
        handle = open(lock_path, "w", encoding="utf-8")
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        handle.write(str(os.getpid()))
        handle.flush()
        _scheduler_lock_handle = handle
        return True
    except OSError:
        return False


def run_pipeline(
    settings: Settings | None = None,
    *,
    force: bool = True,
    trigger: str = "scheduler",
) -> PipelineRunLog:
    """Run ingestion for all URLs, then atomically rebuild the vector index."""
    settings = settings or get_settings()
    settings.ensure_data_directories()

    started_at = datetime.now(timezone.utc).isoformat()
    logger.info("Pipeline started (trigger=%s, force=%s)", trigger, force)

    ingestion_log = run_ingestion(settings, force=force)
    index_result: IndexBuildResult | None = None

    if ingestion_log.successful_urls == 0:
        index_result = IndexBuildResult(
            success=False,
            error="Skipped index rebuild — no URLs ingested successfully",
        )
        logger.error("Pipeline aborted: all URL ingestions failed")
    else:
        try:
            manifest = build_index_atomic(settings)
            index_result = IndexBuildResult(
                success=True,
                chunk_count=int(manifest.get("chunk_count", 0)),
                built_at=str(manifest.get("built_at", "")),
                atomic_swap=bool(manifest.get("atomic_swap")),
            )
            logger.info(
                "Index rebuilt: %s chunks, atomic_swap=%s",
                index_result.chunk_count,
                index_result.atomic_swap,
            )
        except Exception as exc:  # noqa: BLE001 - retain previous index on failure
            index_result = IndexBuildResult(
                success=False,
                error=str(exc),
            )
            logger.exception("Index rebuild failed; previous index retained")

    completed_at = datetime.now(timezone.utc).isoformat()
    pipeline_log = PipelineRunLog(
        started_at=started_at,
        completed_at=completed_at,
        trigger=trigger,
        ingestion=ingestion_log,
        index_build=index_result,
    )
    _write_pipeline_log(settings, pipeline_log)
    return pipeline_log


def _write_pipeline_log(settings: Settings, pipeline_log: PipelineRunLog) -> None:
    with settings.ingestion_log_path.open("w", encoding="utf-8") as handle:
        json.dump(pipeline_log.to_dict(), handle, indent=2, ensure_ascii=False)


def create_scheduler(settings: Settings | None = None) -> BackgroundScheduler:
    """Create APScheduler with daily ingestion job (10:00 IST default)."""
    from apscheduler.schedulers.background import BackgroundScheduler
    from apscheduler.triggers.cron import CronTrigger

    settings = settings or get_settings()
    tz = ZoneInfo(settings.scheduler_timezone)

    scheduler = BackgroundScheduler(timezone=tz)
    scheduler.add_job(
        run_pipeline,
        trigger=CronTrigger(
            hour=settings.scheduler_hour,
            minute=settings.scheduler_minute,
            timezone=tz,
        ),
        kwargs={"settings": settings, "force": True, "trigger": "scheduler"},
        id=JOB_ID,
        name="Daily corpus refresh",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
        misfire_grace_time=3600,
    )
    return scheduler


def start_scheduler(settings: Settings | None = None) -> BackgroundScheduler | None:
    """Start the background scheduler if not already running."""
    settings = settings or get_settings()
    if not _try_acquire_scheduler_lock(settings):
        logger.info(
            "Scheduler lock held by another process; skipping embedded scheduler startup"
        )
        return None

    scheduler = create_scheduler(settings)
    if not scheduler.running:
        scheduler.start()
        logger.info(
            "Scheduler started: daily at %02d:%02d %s",
            settings.scheduler_hour,
            settings.scheduler_minute,
            settings.scheduler_timezone,
        )
    return scheduler


def stop_scheduler(scheduler: BackgroundScheduler | None) -> None:
    """Shut down the scheduler gracefully."""
    if scheduler is not None and scheduler.running:
        scheduler.shutdown(wait=False)
        logger.info("Scheduler stopped")


def scheduler_status(settings: Settings | None = None) -> dict[str, Any]:
    """Return scheduler configuration for health/debug endpoints."""
    settings = settings or get_settings()
    return {
        "enabled": settings.scheduler_enabled,
        "hour": settings.scheduler_hour,
        "minute": settings.scheduler_minute,
        "timezone": settings.scheduler_timezone,
        "job_id": JOB_ID,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Daily ingestion scheduler — run pipeline or start daemon",
    )
    parser.add_argument(
        "--run-now",
        action="store_true",
        help="Run ingestion + atomic index rebuild immediately",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        default=True,
        help="Re-fetch all URLs (default for scheduled runs)",
    )
    parser.add_argument(
        "--daemon",
        action="store_true",
        help="Start scheduler daemon and block (for standalone deployment)",
    )
    return parser.parse_args()


def main() -> int:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    args = parse_args()

    if args.run_now:
        log = run_pipeline(force=args.force, trigger="manual")
        index_ok = log.index_build is not None and log.index_build.success
        print(
            f"Pipeline complete: {log.ingestion.successful_urls}/"
            f"{log.ingestion.total_urls} URLs, index_ok={index_ok}"
        )
        return 0 if log.ingestion.failed_urls == 0 and index_ok else 1

    if args.daemon:
        import time

        scheduler = start_scheduler()
        job = scheduler.get_job(JOB_ID)
        next_run = job.next_run_time if job else None
        print(f"Scheduler running. Next job: {next_run}")
        try:
            while True:
                time.sleep(60)
        except KeyboardInterrupt:
            stop_scheduler(scheduler)
        return 0

    print("Usage: python ingestion/scheduler.py --run-now | --daemon")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
