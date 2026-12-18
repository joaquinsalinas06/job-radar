"""Optional last step: Claude explains fit and gaps for the best new jobs."""
import structlog
from sqlmodel import Session, col, select

from apps.api.database import Job
from services.classify.kev import candidate_context
from services.llm.claude import claude_available, run_skill
from services.matching.profile import load_profile

logger = structlog.get_logger(__name__)

_SCHEMA = {
    "type": "object",
    "properties": {"reviews": {"type": "array", "items": {
        "type": "object",
        "properties": {"id": {"type": "integer"}, "review": {"type": "string"}},
        "required": ["id", "review"],
    }}},
    "required": ["reviews"],
}


async def review_top_jobs(session: Session, top_n: int) -> int:
    if top_n <= 0 or not claude_available():
        return 0
    jobs = session.exec(
        select(Job)
        .where(col(Job.review).is_(None), col(Job.discard_reason).is_(None), Job.status == "new")
        .order_by(col(Job.match_score).desc())
        .limit(top_n)
    ).all()
    if not jobs:
        return 0
    profile = load_profile()
    payload = {
        "candidate": {"context": candidate_context(), "skills": sorted(profile.skills)},
        "jobs": [{"id": j.id, "title": j.title, "company": j.company, "location": j.location,
                  "description": (j.description_clean or "")[:3000]} for j in jobs],
    }
    output = await run_skill("job-review", payload, _SCHEMA)
    by_id = {j.id: j for j in jobs}
    count = 0
    for item in output.get("reviews", []):
        if job := by_id.get(item.get("id")):
            job.review = item["review"]
            session.add(job)
            count += 1
    session.commit()
    return count
