import json
from datetime import datetime, timezone
from typing import Annotated, AsyncGenerator, Optional

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from apps.api.database import Job, get_session
from services.ingestion.pipeline import PipelineResult, run_pipeline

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


@router.get("/pipeline/run-stream")
async def pipeline_run_stream(sources: Optional[str] = None) -> StreamingResponse:
    source_list = sources.split(",") if sources else None

    async def event_generator() -> AsyncGenerator[str, None]:
        yield f"data: {json.dumps({'event': 'start'})}\n\n"

        from pathlib import Path
        import yaml

        config_path = Path(__file__).parent.parent.parent.parent / "config" / "sources.yaml"
        with open(config_path) as f:
            config = yaml.safe_load(f)

        from services.ingestion.pipeline import _build_ingesters, _run_ingester_isolated

        ingesters = _build_ingesters(config, source_list)
        if not ingesters:
            yield f"data: {json.dumps({'event': 'complete', 'total_inserted': 0, 'total_skipped': 0})}\n\n"
            return

        total_inserted = 0
        total_skipped = 0

        for ingester in ingesters:
            yield f"data: {json.dumps({'event': 'ingester_start', 'source': ingester.name})}\n\n"
            try:
                result = await _run_ingester_isolated(ingester)
                total_inserted += result.count
                total_skipped += result.skipped
                yield f"data: {json.dumps({'event': 'ingester_done', 'source': ingester.name, 'new': result.count, 'skipped': result.skipped})}\n\n"
            except Exception as exc:
                logger.error("pipeline.sse_ingester_failed", source=ingester.name, error=str(exc))
                yield f"data: {json.dumps({'event': 'ingester_error', 'source': ingester.name, 'error': str(exc)})}\n\n"

        _state["status"] = "done"
        _state["finished_at"] = datetime.now(timezone.utc).isoformat()
        _state["result"] = {"total_inserted": total_inserted, "total_skipped": total_skipped}
        yield f"data: {json.dumps({'event': 'complete', 'total_inserted': total_inserted, 'total_skipped': total_skipped})}\n\n"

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
