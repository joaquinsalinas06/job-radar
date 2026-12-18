from fastapi import APIRouter, BackgroundTasks, HTTPException
from apscheduler.triggers.cron import CronTrigger

import structlog

from services.scheduler.jobs import (
    get_scheduler_state,
    scheduled_embedding,
    scheduled_ingestion,
    scheduler,
)

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/scheduler", tags=["scheduler"])

_VALID_JOBS = {"ingestion", "embedding"}


def _require_registered(job: str) -> None:
    if scheduler.get_job(job) is None:
        raise HTTPException(status_code=409, detail="Scheduler is disabled (SCHEDULER_ENABLED=false)")


@router.get("/status")
async def scheduler_status() -> dict:
    return get_scheduler_state()


@router.post("/run-now")
async def run_now(background_tasks: BackgroundTasks, job: str = "ingestion") -> dict:
    if job not in _VALID_JOBS:
        raise HTTPException(status_code=422, detail=f"Invalid job '{job}'. Valid: {_VALID_JOBS}")
    if job == "ingestion":
        background_tasks.add_task(scheduled_ingestion)
    else:
        background_tasks.add_task(scheduled_embedding)
    logger.info("scheduler.run_now", job=job)
    return {"status": "started", "job": job}


@router.put("/config")
async def update_config(body: dict) -> dict:
    updated: list[str] = []
    for name in sorted(_VALID_JOBS):
        if f"{name}_cron" in body:
            _require_registered(name)

    if "ingestion_cron" in body:
        try:
            scheduler.reschedule_job(
                "ingestion",
                trigger=CronTrigger.from_crontab(body["ingestion_cron"], timezone="UTC"),
            )
            updated.append("ingestion")
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid ingestion_cron: {exc}")

    if "embedding_cron" in body:
        try:
            scheduler.reschedule_job(
                "embedding",
                trigger=CronTrigger.from_crontab(body["embedding_cron"], timezone="UTC"),
            )
            updated.append("embedding")
        except Exception as exc:
            raise HTTPException(status_code=422, detail=f"Invalid embedding_cron: {exc}")

    if not updated:
        raise HTTPException(status_code=422, detail="Provide ingestion_cron and/or embedding_cron")

    logger.info("scheduler.config_updated", updated=updated)
    return {"updated": updated, **get_scheduler_state()}


@router.post("/pause")
async def pause_job(job: str = "ingestion") -> dict:
    if job not in _VALID_JOBS:
        raise HTTPException(status_code=422, detail=f"Invalid job '{job}'")
    _require_registered(job)
    scheduler.pause_job(job)
    logger.info("scheduler.paused", job=job)
    return {"paused": job, **get_scheduler_state()}


@router.post("/resume")
async def resume_job(job: str = "ingestion") -> dict:
    if job not in _VALID_JOBS:
        raise HTTPException(status_code=422, detail=f"Invalid job '{job}'")
    _require_registered(job)
    scheduler.resume_job(job)
    logger.info("scheduler.resumed", job=job)
    return {"resumed": job, **get_scheduler_state()}
