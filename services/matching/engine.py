"""After ingestion: classify (Kev) → embed (Ollama) → score. Yields progress events."""
import asyncio
from datetime import datetime, timezone
from typing import AsyncGenerator

import httpx
import structlog
from sqlalchemy import text
from sqlmodel import Session, select

from apps.api.config import get_settings
from apps.api.database import Job, engine
from services.classify import kev
from services.embeddings.client import embed_job, embed_profile
from services.embeddings.store import upsert_job_embedding
from services.llm.factory import get_embed_client
from services.matching.profile import load_profile
from services.matching.scorer import apply_result, score_job
from services.matching.location import location_fit
from services.ranking_config import RankingConfig, load_ranking

logger = structlog.get_logger(__name__)

_BATCH = 25  # commit and report progress every N jobs


def _batches(items: list, size: int = _BATCH):
    for i in range(0, len(items), size):
        yield items[i:i + size]


async def classify_jobs(session: Session, cfg: RankingConfig) -> AsyncGenerator[dict, None]:
    if not await kev.is_available():
        logger.warning("classify.kev_offline", url=get_settings().kev_url)
        yield {"event": "warning", "message": "Kev apagado: las ofertas quedan sin filtro de relevancia"}
        return

    context = kev.candidate_context()
    mark = kev.fingerprint(context)
    config = kev.load_classifier_config()
    jobs = session.exec(
        select(Job).where((Job.classified_by == None) | (Job.classified_by != mark))  # noqa: E711
    ).all()
    gate = asyncio.Semaphore(cfg.concurrency.get("kev", 1))
    done = errors = 0

    async with httpx.AsyncClient(timeout=120.0) as client:
        async def one(job: Job) -> None:
            nonlocal errors
            async with gate:
                try:
                    answer = await kev.classify(job, context, client, config)
                except Exception as exc:
                    errors += 1
                    logger.error("classify.error", job_id=job.id, error=str(exc))
                    return
            job.relevance_prob = round(answer["relevance"], 4)
            job.category = answer["category"]
            job.seniority = job.seniority or answer["seniority"]
            job.remote_type = job.remote_type or answer["work_mode"]
            job.classified_by = mark

        for batch in _batches(jobs):
            await asyncio.gather(*(one(j) for j in batch))
            session.add_all(batch)
            session.commit()
            done += len(batch)
            yield {"event": "progress", "step": "classify", "done": done, "total": len(jobs)}
            if errors == done:  # every call failed: the server is broken, stop hammering it
                yield {"event": "warning", "message": "Kev responde con errores; se omite la clasificación"}
                return


async def embed_jobs(session: Session, conn, cfg: RankingConfig, client) -> AsyncGenerator[dict, None]:
    have = {row[0] for row in conn.execute(text("SELECT rowid FROM job_embeddings")).fetchall()}
    # Discarded jobs are never shown, so don't spend time embedding them.
    jobs = [
        j for j in session.exec(select(Job)).all()
        if j.id not in have and (j.relevance_prob is None or j.relevance_prob >= cfg.relevance_threshold)
    ]
    gate = asyncio.Semaphore(cfg.concurrency.get("ollama", 1))

    async def one(job: Job):
        async with gate:
            try:
                return job.id, await embed_job(job, client)
            except Exception as exc:
                logger.error("embed.error", job_id=job.id, error=str(exc))
                return job.id, None

    done = 0
    for batch in _batches(jobs):
        for job_id, vector in await asyncio.gather(*(one(j) for j in batch)):
            if vector:
                upsert_job_embedding(job_id, vector, conn)
        conn.commit()
        done += len(batch)
        yield {"event": "progress", "step": "embed", "done": done, "total": len(jobs)}


def discard_reason(job: Job, cfg: RankingConfig) -> str | None:
    fit, note = location_fit(job, cfg)
    if fit == "no":
        return note
    if job.relevance_prob is None or job.relevance_prob >= cfg.relevance_threshold:
        return None
    return (
        f"Kev: {job.relevance_prob:.0%} de relevancia (mínimo {cfg.relevance_threshold:.0%}), "
        f"categoría {job.category or 'desconocida'}"
    )


async def score_all_jobs(session: Session, conn, cfg: RankingConfig | None = None) -> int:
    """Re-scores everything: it is pure local math, and preferences may have changed."""
    cfg = cfg or load_ranking()
    profile = load_profile()

    client = get_embed_client()
    if await client.is_available():
        try:
            profile.embedding = await embed_profile(get_settings().knowledge_dir, client=client)
        except Exception as exc:
            logger.error("score.no_profile_embedding", error=str(exc))

    count = 0
    for job in session.exec(select(Job)).all():
        try:
            apply_result(job, await score_job(job, profile, conn, cfg))
            job.discard_reason = discard_reason(job, cfg)
            fit, note = location_fit(job, cfg)
            job.location_note = note if fit == "doubt" else None
            if fit == "doubt" and job.match_score is not None:
                job.match_score = round(job.match_score * cfg.doubtful_location_factor, 4)
            job.updated_at = datetime.now(timezone.utc)
            session.add(job)
            count += 1
        except Exception as exc:
            logger.error("score.error", job_id=job.id, error=str(exc))
    session.commit()
    logger.info("score.done", count=count)
    return count


async def iter_processing() -> AsyncGenerator[dict, None]:
    cfg = load_ranking()
    with engine.connect() as conn, Session(engine, expire_on_commit=False) as session:
        yield {"event": "step_start", "step": "classify"}
        async for event in classify_jobs(session, cfg):
            yield event

        yield {"event": "step_start", "step": "embed"}
        client = get_embed_client()
        if await client.is_available():
            async for event in embed_jobs(session, conn, cfg, client):
                yield event
        else:
            logger.warning("embed.ollama_offline")
            yield {"event": "warning", "message": "Ollama apagado: sin similitud semántica"}

        yield {"event": "step_start", "step": "score"}
        scored = await score_all_jobs(session, conn, cfg)
        yield {"event": "scored", "total": scored}


async def run_embed_pipeline() -> dict:
    result = {"classified": 0, "embedded": 0, "scored": 0, "warnings": []}
    async for event in iter_processing():
        if event["event"] == "progress":
            result["classified" if event["step"] == "classify" else "embedded"] = event["done"]
        elif event["event"] == "scored":
            result["scored"] = event["total"]
        elif event["event"] == "warning":
            result["warnings"].append(event["message"])
    return result
