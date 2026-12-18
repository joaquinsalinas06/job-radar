import json
from datetime import datetime, timezone
from typing import Annotated, AsyncGenerator, Optional

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from apps.api.database import Job, engine, get_session
from services.insights import tag_top_jobs
from services.quality import record_run
from services.browser.session import Attention
from services.ingestion.base import IngestResult
from services.ingestion.pipeline import PipelineResult, iter_pipeline, run_pipeline
from services.matching.engine import iter_processing
from services.memory import update_memory
from services.offers import batch as offer_batch
from services.ranking_config import load_ranking
from services.review import review_top_jobs

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api", tags=["pipeline"])

# In-memory pipeline state (sufficient for Phase 2; APScheduler in Phase 6)
_state: dict = {
    "status": "idle",
    "started_at": None,
    "finished_at": None,
    "result": None,
}


async def _pipeline_task(sources: Optional[list[str]]) -> None:
    _state["status"] = "running"
    _state["started_at"] = datetime.now(timezone.utc).isoformat()
    _state["result"] = None
    try:
        result: PipelineResult = await run_pipeline(sources)
        _state["result"] = result.to_dict()
        _state["status"] = "done"
    except Exception as exc:
        logger.error("pipeline.task_failed", error=str(exc))
        _state["status"] = "error"
        _state["result"] = {"error": str(exc)}
    finally:
        _state["finished_at"] = datetime.now(timezone.utc).isoformat()


async def _after_ingestion() -> AsyncGenerator[dict, None]:
    """Each step reports its own failure so a later one can still run."""
    try:
        async for event in iter_processing():
            yield event
    except Exception as exc:
        logger.error("pipeline.processing_failed", error=str(exc))
        yield {"event": "warning", "message": f"Falló el ranking: {exc}"}

    try:
        with Session(engine) as session:
            yield {"event": "step_start", "step": "review"}
            reviewed = await review_top_jobs(session, load_ranking().top_n_for_claude_review)
            yield {"event": "reviewed", "total": reviewed}
    except Exception as exc:
        logger.error("pipeline.review_failed", error=str(exc))
        yield {"event": "warning", "message": f"Claude no pudo revisar el top: {exc}"}

    try:
        with Session(engine) as session:
            yield {"event": "step_start", "step": "tag"}
            tagged = await tag_top_jobs(session, load_ranking().top_n_for_claude_brief,
                                        since=datetime.fromisoformat(_state["started_at"]))
            yield {"event": "tagged", "total": tagged}
    except Exception as exc:
        logger.error("pipeline.tagging_failed", error=str(exc))
        yield {"event": "warning", "message": f"Claude no pudo etiquetar el top: {exc}"}

    if offer_batch.start():
        yield {"event": "analysis", "message": "Claude está revisando sueldos y beneficios en segundo plano"}

    try:
        with Session(engine) as session:
            if summary := await update_memory(session):
                yield {"event": "memory", "message": summary}
    except Exception as exc:
        logger.error("pipeline.memory_failed", error=str(exc))
        yield {"event": "warning", "message": f"No pude actualizar la memoria: {exc}"}


def _sse(event: str, **data: object) -> str:
    return f"data: {json.dumps({'event': event, **data})}\n\n"


@router.get("/pipeline/run-stream")
async def pipeline_run_stream(sources: Optional[str] = None, terms: Optional[str] = None) -> StreamingResponse:
    source_list = sources.split(",") if sources else None
    # What to search for this time (from the chat), instead of the terms in sources.yaml.
    term_list = [t.strip()[:60] for t in terms.split(",") if t.strip()][:6] if terms else None

    async def event_generator() -> AsyncGenerator[str, None]:
        if _state["status"] == "running":
            yield _sse("error", error="already_running")
            yield _sse("complete", total_inserted=0, total_skipped=0)
            return

        _state.update(status="running", started_at=datetime.now(timezone.utc).isoformat(), result=None)
        totals = PipelineResult()
        try:
            yield _sse("start")
            async for item in iter_pipeline(source_list, terms=term_list):
                if isinstance(item, Attention):
                    yield _sse("attention", message=item.message)
                    continue
                if not isinstance(item, IngestResult):
                    yield _sse("ingester_start", source=item.name)
                    continue
                totals.results.append(item)
                if item.success:
                    yield _sse("ingester_done", source=item.source, new=item.count, skipped=item.skipped)
                else:
                    yield _sse("ingester_error", source=item.source, error="; ".join(item.errors))
            warnings: list[str] = []
            async for event in _after_ingestion():
                if event["event"] == "warning":
                    warnings.append(str(event["message"]))
                yield _sse(event.pop("event"), **event)
            record_run(totals.results, warnings)
            _state.update(status="done", result=totals.to_dict())
            yield _sse("complete", total_inserted=totals.total_inserted, total_skipped=totals.total_skipped)
        except Exception as exc:
            logger.error("pipeline.stream_failed", error=str(exc))
            _state.update(status="error", result={"error": str(exc)})
            yield _sse("error", error=str(exc))
            yield _sse("complete", total_inserted=totals.total_inserted, total_skipped=totals.total_skipped)
        finally:
            if _state["status"] == "running":  # client disconnected mid-run
                _state["status"] = "idle"
            _state["finished_at"] = datetime.now(timezone.utc).isoformat()

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/pipeline/run")
async def pipeline_run(
    background_tasks: BackgroundTasks,
    sources: Optional[list[str]] = None,
) -> dict:
    if _state["status"] == "running":
        return {"status": "already_running"}
    background_tasks.add_task(_pipeline_task, sources)
    return {"status": "started"}


@router.get("/pipeline/status")
async def pipeline_status() -> dict:
    return _state


@router.patch("/jobs/{job_id}/status")
async def update_job_status(
    job_id: int,
    body: dict,
    session: Annotated[Session, Depends(get_session)],
) -> dict:
    valid_statuses = {"new", "reviewing", "applied", "rejected", "offer"}
    new_status = body.get("status")
    if new_status not in valid_statuses:
        raise HTTPException(status_code=422, detail=f"Invalid status. Valid: {valid_statuses}")
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    job.status = new_status
    from datetime import datetime
    job.updated_at = datetime.now(timezone.utc)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job.model_dump()
