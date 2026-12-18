"""Automatic tagging of a posting (Claude) and how it compares with you (deterministic)."""
from datetime import datetime, timezone

import structlog
from sqlmodel import Session, col, select

from apps.api.database import Job
from services.extraction.regex_extractors import extract_tech
from services.llm.claude import claude_available, run_skill
from services.matching.profile import load_profile
from services.normalization.skills import canonical_set

logger = structlog.get_logger(__name__)

_TEXT = {"type": ["string", "null"]}
_LIST = {"type": "array", "items": {"type": "string"}}
_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        **{k: _TEXT for k in ("salary", "experience", "english", "contract", "work_mode", "how_to_apply")},
        **{k: _LIST for k in ("tags", "must_have", "nice_to_have", "responsibilities", "benefits",
                              "red_flags", "interview_topics")},
    },
    "required": ["summary", "tags", "must_have", "nice_to_have", "responsibilities", "red_flags"],
}


async def brief_job(job: Job) -> dict:
    return await run_skill("job-brief", {"job": {
        "title": job.title, "company": job.company, "location": job.location,
        "description": (job.description_clean or "")[:7000],
    }}, _SCHEMA)


def requirement_match(requirements: list[str], my_skills: set[str]) -> list[dict]:
    """have: True/False when the requirement names technologies, None when we cannot tell."""
    result = []
    for text in requirements:
        needed = canonical_set(extract_tech(text))
        result.append({"text": text, "have": bool(needed & my_skills) if needed else None})
    return result


async def tag_top_jobs(session: Session, top_n: int, since: datetime | None = None) -> int:
    """What this search brought (from `since`) goes first; the rest of the quota goes to the best backlog."""
    if top_n <= 0 or not claude_available():
        return 0
    jobs = session.exec(
        select(Job)
        .where(col(Job.insights).is_(None), col(Job.discard_reason).is_(None),
               col(Job.description_clean).is_not(None), col(Job.match_score).is_not(None))
        .order_by(*([(col(Job.ingested_at) >= since).desc()] if since else []), col(Job.match_score).desc())
        .limit(top_n * 2)
    ).all()
    count = 0
    for job in [j for j in jobs if j.description_clean][:top_n]:
        try:
            job.insights = await brief_job(job)
        except Exception as exc:
            logger.error("insights.failed", job_id=job.id, error=str(exc))
            if count == 0:
                raise
            continue
        session.add(job)
        session.commit()
        count += 1
    return count


def job_context(session: Session, job: Job) -> dict:
    """Numbers that put one posting next to the rest of your search."""
    mine = canonical_set(load_profile().skills)
    others = session.exec(select(Job).where(col(Job.discard_reason).is_(None))).all()
    scores = [j.match_score for j in others if j.match_score is not None]
    stacks = [set(j.stack) for j in others if j.stack]
    skills = [
        {"name": name, "have": bool(canonical_set([name]) & mine),
         "demand": round(sum(name in s for s in stacks) / len(stacks), 3) if stacks else 0.0}
        for name in (job.stack or [])
    ]
    seen = job.posted_at or job.ingested_at
    age = (datetime.now(timezone.utc) - seen.replace(tzinfo=timezone.utc)).days if seen else None
    similar = sorted(
        (j for j in others if j.id != job.id and job.category and j.category == job.category and j.match_score),
        key=lambda j: j.match_score, reverse=True,
    )[:4]
    return {
        "better_than": round(sum(s < job.match_score for s in scores) / len(scores), 3)
        if scores and job.match_score is not None else None,
        "compared_with": len(scores),
        "skills": sorted(skills, key=lambda s: -s["demand"]),
        "age_days": max(0, age) if age is not None else None,
        "posted": bool(job.posted_at),
        "requirements": requirement_match((job.insights or {}).get("must_have", []), mine),
        "nice": requirement_match((job.insights or {}).get("nice_to_have", []), mine),
        "similar": [{"id": j.id, "title": j.title, "company": j.company, "match_score": j.match_score} for j in similar],
    }
