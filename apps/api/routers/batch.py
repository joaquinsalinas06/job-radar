"""Natural language commands and batch applications."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import Session, col, select

from apps.api.database import Application, Job, Proposal, get_session
from services.apply import proposals
from services.apply.agent import mini_yo_is_example
from services.apply.runner import run_agent_batch, run_batch, send_approved
from services.llm.claude import claude_available, run_skill
from services.matching.location import location_score
from services.ranking_config import load_ranking

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api", tags=["batch"])

SessionDep = Annotated[Session, Depends(get_session)]

_state: dict = {"status": "idle", "error": None}
_MAX_BATCH = 25
_CATEGORIES = ["backend", "frontend", "fullstack", "data_ai", "devops_cloud", "qa_support", "other_tech", "non_tech"]


class JobFilter(BaseModel):
    home_only: bool = False  # only jobs in your country
    remote_type: Literal["remote", "hybrid", "onsite"] | None = None
    seniority: list[str] = []
    categories: list[str] = []
    sources: list[str] = []
    min_score: float | None = None
    include_terms: list[str] = []
    exclude_terms: list[str] = []
    limit: int = 10


class Plan(BaseModel):
    understood: bool = True  # False: the command was not a job request
    action: Literal["tailor", "apply", "email"] = "tailor"
    mode: Literal["review", "auto"] = "review"
    filter: JobFilter = Field(default_factory=JobFilter)
    explanation: str = ""


def matching_jobs(session: Session, f: JobFilter) -> list[Job]:
    """Claude only describes the filter; this code runs it."""
    query = select(Job).where(Job.status == "new", col(Job.discard_reason).is_(None))
    if f.remote_type:
        query = query.where(Job.remote_type == f.remote_type)
    if f.seniority:
        query = query.where(col(Job.seniority).in_(f.seniority))
    if f.categories:
        query = query.where(col(Job.category).in_(f.categories))
    if f.sources:
        query = query.where(col(Job.source).in_(f.sources))
    if f.min_score is not None:
        query = query.where(Job.match_score >= f.min_score)
    sent = select(Application.job_id).where(Application.status == "sent")
    query = query.where(col(Job.id).not_in(sent)).order_by(col(Job.match_score).desc())

    limit = max(1, min(f.limit, _MAX_BATCH))
    cfg = load_ranking()
    found: list[Job] = []
    for job in session.exec(query):
        haystack = f"{job.title} {job.company} {job.description_clean or ''}".lower()
        head = f"{job.title} {job.company}".lower()
        if f.home_only and location_score(job, cfg)[0] < cfg.location_scores["home"]:
            continue
        if any(t.lower() in head for t in f.exclude_terms):
            continue
        if f.include_terms and not any(t.lower() in haystack for t in f.include_terms):
            continue
        found.append(job)
        if len(found) == limit:
            break
    return found


def _preview(jobs: list[Job]) -> list[dict]:
    return [{"id": j.id, "title": j.title, "company": j.company, "match_score": j.match_score,
             "remote_type": j.remote_type, "source": j.source} for j in jobs]


class CommandIn(BaseModel):
    command: str = Field(min_length=3, max_length=1000)


@router.post("/batch/plan")
async def plan_batch(body: CommandIn, session: SessionDep) -> dict:
    if not claude_available():
        raise HTTPException(status_code=503, detail="Claude Code no está instalado")
    try:
        output = await run_skill(
            "batch-plan",
            {"command": body.command, "categories": _CATEGORIES, "default_limit": 10},
            Plan.model_json_schema(),
        )
        plan = Plan.model_validate(output)
    except Exception as exc:
        logger.error("batch.plan_failed", error=str(exc))
        raise HTTPException(status_code=502, detail=f"No pude interpretar el comando: {exc}")
    jobs = matching_jobs(session, plan.filter) if plan.understood else []
    return {"plan": plan.model_dump(), "jobs": _preview(jobs)}


class RunIn(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=_MAX_BATCH)
    action: Literal["tailor", "apply", "email"]
    mode: Literal["review", "auto"] = "review"


async def _exclusive(task, *args) -> None:
    try:
        await task(*args)
        _state.update(status="done", error=None)
    except Exception as exc:
        logger.error("batch.task_failed", error=str(exc))
        _state.update(status="error", error=str(exc)[:500])


def _start(background_tasks: BackgroundTasks, task, *args) -> dict:
    if _state["status"] == "running":
        raise HTTPException(status_code=409, detail="Ya hay un lote en curso")
    _state.update(status="running", error=None, step=None, current=None, done=0, total=0)
    background_tasks.add_task(_exclusive, task, *args)
    return {"status": "started"}


@router.post("/batch/run")
async def batch_run(body: RunIn, background_tasks: BackgroundTasks) -> dict:
    return _start(background_tasks, run_batch, body.job_ids, body.action, body.mode, _state.update)


@router.get("/batch/status")
async def batch_status() -> dict:
    return _state


class SendIn(BaseModel):
    application_ids: list[int] = Field(min_length=1, max_length=_MAX_BATCH)


@router.post("/applications/send")
async def send(body: SendIn, background_tasks: BackgroundTasks, session: SessionDep) -> dict:
    """Your tick in the app is your yes for the version in the capture. Already approved by message also goes."""
    ready = [i for i in body.application_ids
             if proposals.approve_from_web(session, i) or proposals.approved_digest(session, i)]
    if not ready:
        raise HTTPException(status_code=409, detail="Ninguna tiene una aprobación vigente: vuelve a llenarlas")
    return _start(background_tasks, send_approved, ready)


@router.get("/approvals")
async def list_approvals(session: SessionDep) -> list[dict]:
    proposals.expire_old(session)
    rows = session.exec(select(Proposal).order_by(col(Proposal.id).desc()).limit(100)).all()
    return [p.model_dump() for p in rows]


class AgentRunIn(BaseModel):
    job_ids: list[int] = Field(min_length=1, max_length=_MAX_BATCH)


@router.post("/agent/run")
async def agent_run(body: AgentRunIn, background_tasks: BackgroundTasks) -> dict:
    """«Postular con Claude»: the agent fills each chosen form and asks for your yes. It submits nothing."""
    if not claude_available():
        raise HTTPException(status_code=503, detail="Claude Code no está instalado")
    if mini_yo_is_example():
        raise HTTPException(status_code=409, detail="Primero crea tu mini yo: copia knowledge/mini-yo a data/mini-yo y llénalo")
    return _start(background_tasks, run_agent_batch, body.job_ids, _state.update)


@router.post("/approvals/{proposal_id}/{decision}")
async def answer_approval(proposal_id: int, decision: Literal["approve", "reject"],
                          background_tasks: BackgroundTasks, session: SessionDep) -> dict:
    """Your yes or no in the app, for one proposal. A yes submits that exact version right away."""
    proposal = proposals.answer_in_app(session, proposal_id, decision == "approve")
    if proposal is None:
        raise HTTPException(status_code=409, detail="Esa propuesta ya no está vigente")
    if proposal.status == "approved":
        return _start(background_tasks, send_approved, [proposal.application_id])
    return {"status": proposal.status}


@router.post("/approvals/poll")
async def poll_approvals(background_tasks: BackgroundTasks, session: SessionDep) -> dict:
    """Read your replies; what you approved is submitted right away."""
    changed = proposals.poll(session)
    approved = [p.application_id for p in changed if p.status == "approved"]
    started = bool(approved) and _state["status"] != "running"
    if started:
        _start(background_tasks, send_approved, approved)
    return {"changed": [{"code": p.code, "status": p.status} for p in changed], "sending": approved if started else []}


@router.post("/applications/{application_id}/mark-sent")
async def mark_sent(application_id: int, session: SessionDep) -> dict:
    """You applied by hand on the portal: record it so the offer stops showing up as pending."""
    application = session.get(Application, application_id)
    job = session.get(Job, application.job_id) if application else None
    if not application or not job:
        raise HTTPException(status_code=404, detail="Postulación no encontrada")
    application.status, application.error, job.status = "sent", None, "applied"
    application.updated_at = datetime.now(timezone.utc)
    session.add(application)
    session.add(job)
    session.commit()
    logger.info("apply.marked_sent", job_id=job.id)
    return {"status": "sent"}


@router.get("/applications")
async def list_applications(session: SessionDep) -> list[dict]:
    rows = session.exec(
        select(Application, Job).where(Application.job_id == Job.id).order_by(col(Application.id).desc()).limit(200)
    ).all()
    return [
        {**a.model_dump(), "title": j.title, "company": j.company, "url": j.url, "source": j.source}
        for a, j in rows
    ]


@router.get("/applications/{application_id}/screenshot")
async def screenshot(application_id: int, session: SessionDep) -> FileResponse:
    application = session.get(Application, application_id)
    if not application or not application.screenshot_path or not Path(application.screenshot_path).exists():
        raise HTTPException(status_code=404, detail="Sin captura")
    return FileResponse(application.screenshot_path, media_type="image/png")
