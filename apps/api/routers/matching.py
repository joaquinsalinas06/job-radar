from typing import Annotated, Optional

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlmodel import Session, col, select

from apps.api.database import Job, get_session
from services.matching.engine import run_embed_pipeline
from services.matching.location import location_score
from services.ranking_config import load_ranking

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


def _salary(job: Job) -> dict:
    return {k: getattr(job, k) for k in ("salary_min", "salary_max", "salary_currency", "salary_period", "salary_monthly")}


def _group_copies(jobs: list[Job]) -> tuple[list[Job], dict[int, list[str]]]:
    """The same posting (company + title + city) shows once; the first in the current order wins."""
    first: dict[str, Job] = {}
    copies: dict[int, list[str]] = {}
    kept: list[Job] = []
    for job in jobs:
        key = job.dedup_key or f"id:{job.id}"
        if winner := first.get(key):
            copies.setdefault(winner.id, []).append(job.source)
        else:
            first[key] = job
            kept.append(job)
    return kept, copies


@router.get("/jobs/{job_id}")
async def get_job(job_id: int, session: SessionDep) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "title": job.title,
        "company": job.company,
        "location": job.location,
        "apply_email": job.apply_email,
        "description": job.description_clean,
        "relevance_prob": job.relevance_prob,
        "category": job.category,
        "discard_reason": job.discard_reason,
        "location_note": job.location_note,
        "review": job.review,
        "url": job.url,
        "source": job.source,
        "seniority": job.seniority,
        "remote_type": job.remote_type,
        **_salary(job),
        "benefits": job.benefits or [],
        "rating": job.offer_rating,
        "offer": job.offer,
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
    discarded: bool = False,
    area: Optional[str] = None,  # "home" | "remote"
    q: Optional[str] = None,
    with_salary: bool = False,
    min_salary: Optional[float] = None,  # soles per month
    benefit: Optional[str] = None,
    rating: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    query = select(Job).where(
        col(Job.discard_reason).is_not(None) if discarded else col(Job.discard_reason).is_(None)
    )
    floor = load_ranking().min_score_to_show
    if min_score is None and floor > 0:
        query = query.where((col(Job.match_score).is_(None)) | (Job.match_score >= floor))

    if min_score is not None:
        query = query.where(Job.match_score >= min_score)
    if remote is not None:
        query = query.where(Job.remote_type == remote)
    if source is not None:
        query = query.where(Job.source == source)
    if seniority is not None:
        query = query.where(Job.seniority == seniority)

    if with_salary:
        query = query.where(col(Job.salary_monthly).is_not(None))
    if min_salary:
        query = query.where(Job.salary_monthly >= min_salary)
    if rating is not None:
        query = query.where(Job.offer_rating == rating)

    if sort == "salary":
        query = query.order_by(col(Job.salary_monthly).desc().nulls_last(), col(Job.match_score).desc())
    elif sort == "score":
        query = query.order_by(Job.match_score.desc())
    else:
        query = query.order_by(Job.ingested_at.desc())

    cfg = load_ranking()

    def is_home(job: Job) -> bool:
        return location_score(job, cfg)[0] >= cfg.location_scores["home"]

    # ponytail: filters in Python over every row; a column if the table reaches tens of thousands
    found = session.exec(query).all()
    if benefit:
        found = [j for j in found if benefit in (j.benefits or [])]
    if q:
        needle = q.lower()
        found = [j for j in found if needle in f"{j.title} {j.company}".lower()]
    found, copies = _group_copies(found)
    counts = {"all": len(found), "home": sum(map(is_home, found)), "remote": sum(j.remote_type == "remote" for j in found)}
    if area == "home":
        found = [j for j in found if is_home(j)]
    elif area == "remote":
        found = [j for j in found if j.remote_type == "remote"]
    total = len(found)
    jobs = found[offset:offset + limit]

    return {
        "total": total,
        "counts": counts,
        "offset": offset,
        "limit": limit,
        "jobs": [
            {
                "id": j.id,
                "title": j.title,
                "company": j.company,
                "location": j.location,
                "category": j.category,
                "relevance_prob": j.relevance_prob,
                "discard_reason": j.discard_reason,
                "location_note": j.location_note,
                "tags": (j.insights or {}).get("tags", []),
                "source": j.source,
                "seniority": j.seniority,
                "remote_type": j.remote_type,
                **_salary(j),
                "benefits": j.benefits or [],
                "rating": j.offer_rating,
                "also_in": copies.get(j.id, []),
                "match_score": j.match_score,
                "skill_gaps": j.skill_gaps,
                "matched": [t for t in (j.stack or []) if t not in (j.skill_gaps or [])],
                "home": is_home(j),
                "url": j.url,
            }
            for j in jobs
        ],
    }
