"""APScheduler singleton and scheduled job definitions."""

from __future__ import annotations

import structlog
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

logger = structlog.get_logger(__name__)

# Module-level singleton — shared by routers and main.py
scheduler: AsyncIOScheduler = AsyncIOScheduler(timezone="UTC")

_ingestion_state: dict = {
    "status": "idle",
    "last_run": None,
    "last_result": None,
}

_embedding_state: dict = {
    "status": "idle",
    "last_run": None,
    "last_result": None,
}


async def scheduled_ingestion() -> None:
    from datetime import datetime, timezone

    from services.ingestion.pipeline import run_pipeline

    _ingestion_state["status"] = "running"
    _ingestion_state["last_run"] = datetime.now(timezone.utc).isoformat()
    logger.info("scheduler.ingestion.start")

    try:
        result = await run_pipeline()
        _ingestion_state["last_result"] = result.to_dict()
        _ingestion_state["status"] = "done"
        logger.info("scheduler.ingestion.complete", **result.to_dict())
    except Exception as exc:
        logger.error("scheduler.ingestion.failed", error=str(exc))
        _ingestion_state["last_result"] = {"error": str(exc)}
        _ingestion_state["status"] = "error"


async def scheduled_embedding() -> None:
    from datetime import datetime, timezone

    from services.matching.engine import run_embed_pipeline

    _embedding_state["status"] = "running"
    _embedding_state["last_run"] = datetime.now(timezone.utc).isoformat()
    logger.info("scheduler.embedding.start")

    try:
        result = await run_embed_pipeline()
        _embedding_state["last_result"] = result
        _embedding_state["status"] = "done"
        logger.info("scheduler.embedding.complete", **result)
    except Exception as exc:
        logger.error("scheduler.embedding.failed", error=str(exc))
        _embedding_state["last_result"] = {"error": str(exc)}
        _embedding_state["status"] = "error"


def setup_jobs(ingestion_cron: str, embedding_cron: str) -> None:
    """Register both cron jobs on the scheduler. Call before scheduler.start()."""
    scheduler.add_job(
        scheduled_ingestion,
        CronTrigger.from_crontab(ingestion_cron, timezone="UTC"),
        id="ingestion",
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    scheduler.add_job(
        scheduled_embedding,
        CronTrigger.from_crontab(embedding_cron, timezone="UTC"),
        id="embedding",
        replace_existing=True,
        misfire_grace_time=3600,
        coalesce=True,
    )
    logger.info("scheduler.jobs_registered", ingestion_cron=ingestion_cron, embedding_cron=embedding_cron)


def get_scheduler_state() -> dict:
    """Return current scheduler state for /health and /api/scheduler/status."""
    from apps.api.config import get_settings

    jobs = {j.id: j for j in scheduler.get_jobs()}

    ingestion_job = jobs.get("ingestion")
    embedding_job = jobs.get("embedding")

    return {
        "enabled": get_settings().scheduler_enabled,
        "running": scheduler.running,
        "ingestion": {
            **_ingestion_state,
            "next_run_time": (
                ingestion_job.next_run_time.isoformat()
                if ingestion_job and ingestion_job.next_run_time
                else None
            ),
        },
        "embedding": {
            **_embedding_state,
            "next_run_time": (
                embedding_job.next_run_time.isoformat()
                if embedding_job and embedding_job.next_run_time
                else None
            ),
        },
    }
