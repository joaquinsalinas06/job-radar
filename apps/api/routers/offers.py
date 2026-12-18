"""Background analysis of what each offer gives you."""
from typing import Optional

from fastapi import APIRouter
from sqlmodel import Session

from apps.api.config import get_settings
from apps.api.database import engine
from services.llm.claude import read_status
from services.offers import batch

router = APIRouter(prefix="/api/offers", tags=["offers"])


@router.get("/status")
async def status() -> dict:
    with Session(engine) as session:
        waiting = len(batch.pending(session))
    return {**batch.state, "pending": waiting, "account": read_status().get("batch_account"),
            "config_dir": get_settings().claude_batch_config_dir}


@router.post("/analyze")
async def analyze(limit: Optional[int] = None) -> dict:
    return {"started": batch.start(limit)}


@router.post("/stop")
async def stop() -> dict:
    batch.stop()
    return {"status": batch.state["status"]}
