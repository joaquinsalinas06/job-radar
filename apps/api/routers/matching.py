from typing import Annotated, Optional

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlmodel import Session, select

from apps.api.database import Job, get_session
from services.matching.engine import run_embed_pipeline

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api", tags=["matching"])

SessionDep = Annotated[Session, Depends(get_session)]

_embed_state: dict = {"status": "idle", "last_result": None}


async def _run_embed_task() -> None:
    _embed_state["status"] = "running"
    try:
        result = await run_embed_pipeline()
        _embed_state["last_result"] = result
        _embed_state["status"] = "done"
        logger.info("embed_pipeline.complete", **result)
    except Exception as exc:
        _embed_state["status"] = "error"
        _embed_state["last_result"] = {"error": str(exc)}
        logger.error("embed_pipeline.failed", error=str(exc))


@router.post("/pipeline/embed")
async def trigger_embed(background_tasks: BackgroundTasks) -> dict:
    if _embed_state["status"] == "running":
        raise HTTPException(status_code=409, detail="Embed pipeline already running")
    background_tasks.add_task(_run_embed_task)
    return {"status": "started"}


@router.get("/pipeline/embed/status")
async def embed_status() -> dict:
    return _embed_state


@router.get("/jobs/{job_id}")
async def get_job(job_id: int, session: SessionDep) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "url": job.url,
        "source": job.source,
        "seniority": job.seniority,
        "remote_type": job.remote_type,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "stack": job.stack,
        "ats_keywords": job.ats_keywords,
        "match_score": job.match_score,
        "score_breakdown": job.score_breakdown,
        "skill_gaps": job.skill_gaps,
        "status": job.status,
        "posted_at": job.posted_at,
        "ingested_at": job.ingested_at,
    }


@router.get("/jobs")
async def list_jobs(
    session: SessionDep,
    min_score: Optional[float] = None,
    remote: Optional[str] = None,
    source: Optional[str] = None,
    seniority: Optional[str] = None,
    sort: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    query = select(Job)

    if min_score is not None:
        query = query.where(Job.match_score >= min_score)
    if remote is not None:
        query = query.where(Job.remote_type == remote)
    if source is not None:
        query = query.where(Job.source == source)
    if seniority is not None:
        query = query.where(Job.seniority == seniority)

    if sort == "score":
        query = query.order_by(Job.match_score.desc())
    else:
        query = query.order_by(Job.ingested_at.desc())

    total = len(session.exec(query).all())
    jobs = session.exec(query.offset(offset).limit(limit)).all()

    return {
        "total": total,
        "offset": offset,
        "limit": limit,
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "source": j.source,
                "seniority": j.seniority,
                "remote_type": j.remote_type,
                "salary_min": j.salary_min,
                "match_score": j.match_score,
                "skill_gaps": j.skill_gaps,
                "url": j.url,
            }
            for j in jobs
        ],
    }
