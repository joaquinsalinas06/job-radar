from datetime import datetime, timezone

import structlog
from sqlalchemy import text
from sqlmodel import Session, select

from apps.api.database import Job, engine
from services.embeddings.client import embed_job, embed_profile
from services.embeddings.store import upsert_job_embedding
from services.llm.factory import get_ai_client
from services.matching.profile import UserProfile, load_profile
from services.matching.scorer import score_job

logger = structlog.get_logger(__name__)


async def embed_all_jobs(session: Session, conn) -> int:
    client = get_ai_client()
    if not await client.is_available():
        raise RuntimeError(f"AI provider '{type(client).__name__}' not available")

    jobs = session.exec(select(Job)).all()
    embedded_ids = {
        row[0]
        for row in conn.execute(text("SELECT rowid FROM job_embeddings")).fetchall()
    }

    count = 0
    for job in jobs:
        if job.id in embedded_ids:
            continue
        try:
            emb = await embed_job(job, client)
            upsert_job_embedding(job.id, emb, conn)
            count += 1
        except Exception as exc:
            logger.error("embed_all_jobs.error", job_id=job.id, error=str(exc))

    conn.commit()
    logger.info("embed_all_jobs.done", count=count)
    return count


async def score_all_jobs(session: Session, conn) -> int:
    profile = load_profile()

    try:
        client = get_ai_client()
        if await client.is_available():
            profile.embedding = await embed_profile(client=client)
    except Exception as exc:
        logger.warning("score_all_jobs.no_profile_embedding", error=str(exc))
        profile.embedding = None

    jobs = session.exec(select(Job).where(Job.match_score == None)).all()  # noqa: E711
    count = 0

    for job in jobs:
        try:
            result = await score_job(job, profile, conn)
            job.match_score = result.match_score
            job.semantic_score = result.semantic
            job.keyword_score = result.keyword
            job.skill_score = result.skill
            job.seniority_score = result.seniority
            job.preferences_score = result.preferences
            job.score_breakdown = {
                "semantic": result.semantic,
                "keyword": result.keyword,
                "skill": result.skill,
                "seniority": result.seniority,
                "preferences": result.preferences,
            }
            job.skill_gaps = result.skill_gaps
            job.updated_at = datetime.now(timezone.utc)
            session.add(job)
            count += 1
        except Exception as exc:
            logger.error("score_all_jobs.error", job_id=job.id, error=str(exc))

    session.commit()
    conn.commit()
    logger.info("score_all_jobs.done", count=count)
    return count


async def run_embed_pipeline() -> dict:
    with engine.connect() as conn:
        with Session(engine) as session:
            embedded = await embed_all_jobs(session, conn)
            scored = await score_all_jobs(session, conn)
    return {"embedded": embedded, "scored": scored}
