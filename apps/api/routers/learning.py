"""Feedback, learned memory and ranking configuration."""
from pathlib import Path
from typing import Annotated, Literal

import structlog
import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ValidationError
from sqlmodel import Session

from apps.api.database import Feedback, Job, get_session
from services import memory
from services.ranking_config import RANKING_PATH, RankingConfig, load_ranking, memory_overrides

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api", tags=["learning"])

SessionDep = Annotated[Session, Depends(get_session)]


class FeedbackIn(BaseModel):
    signal: Literal["up", "down", "applied", "rejected", "interview"]
    comment: str | None = None


@router.post("/jobs/{job_id}/feedback")
async def add_feedback(job_id: int, body: FeedbackIn, session: SessionDep) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    session.add(Feedback(job_id=job_id, signal=body.signal, comment=body.comment))
    if body.signal in ("applied", "rejected"):
        job.status = body.signal
        session.add(job)
    session.commit()
    return {"status": "ok"}


@router.get("/memory")
async def get_memory() -> dict:
    return {"content": memory.read_memory(), "history": memory.history()}


class MemoryIn(BaseModel):
    content: str


@router.put("/memory")
async def put_memory(body: MemoryIn) -> dict:
    memory.write_memory(body.content)
    return {"status": "ok"}


@router.post("/memory/update")
async def update_memory(session: SessionDep) -> dict:
    try:
        summary = await memory.update_memory(session)
    except Exception as exc:
        logger.error("memory.update_failed", error=str(exc))
        raise HTTPException(status_code=502, detail=str(exc))
    return {"summary": summary or "No hay feedback nuevo (o Claude no está disponible)"}


@router.get("/ranking")
async def get_ranking() -> dict:
    return {
        "yaml": RANKING_PATH.read_text(encoding="utf-8"),
        "effective": load_ranking().model_dump(),
        "learned_overrides": memory_overrides(),
    }


class RankingIn(BaseModel):
    yaml: str


@router.put("/ranking")
async def put_ranking(body: RankingIn) -> dict:
    try:
        RankingConfig(**yaml.safe_load(body.yaml))
    except (yaml.YAMLError, ValidationError, TypeError) as exc:
        raise HTTPException(status_code=422, detail=str(exc))
    RANKING_PATH.write_text(body.yaml, encoding="utf-8")
    logger.info("ranking.updated")
    return {"status": "ok"}
