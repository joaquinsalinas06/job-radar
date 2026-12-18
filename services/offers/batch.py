"""What each posting offers and whether it is worth it: Claude haiku, several postings per call,
on its own subscription account. Runs in the background and resumes where it stopped."""
import asyncio
import re
import statistics
from typing import Optional

import structlog
from sqlmodel import Session, col, select

from apps.api.config import get_settings
from apps.api.database import Job, engine
from services.classify.kev import candidate_context
from services.llm.claude import QuotaStop, claude_available, run_skill
from services.matching.location import location_score
from services.offers.salary import apply_salary, salary_config
from services.ranking_config import load_ranking

logger = structlog.get_logger(__name__)

RATINGS = ("buena", "regular", "mala")
_MIN_TEXT = 200  # less than this and there is nothing to judge
_LIST = {"type": "array", "items": {"type": "string"}}
_NUM = {"type": ["number", "null"]}
_TEXT = {"type": ["string", "null"]}
_SCHEMA = {
    "type": "object",
    "properties": {"offers": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "id": {"type": "integer"}, "rating": {"type": "string", "enum": list(RATINGS)},
            **{k: _LIST for k in ("reasons", "pros", "cons", "alerts", "benefits")},
            "salary_min": _NUM, "salary_max": _NUM,
            **{k: _TEXT for k in ("salary_currency", "salary_period", "contract", "schedule")},
        },
        "required": ["id", "rating", "reasons", "benefits"],
    }}},
    "required": ["offers"],
}

state: dict = {"status": "idle", "done": 0, "total": 0, "error": None}
_task: Optional[asyncio.Task] = None


def numbers_in(text: str) -> set[float]:
    """Every figure written in the text, however it is punctuated: 4.500 / 4,500.00 / 4 500 / 90k."""
    found: set[float] = set()
    for raw, thousands in re.findall(r"(\d{1,3}(?:[.,  ]\d{3})+(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?)\s*([kK])?", text):
        decimals = re.search(r"[.,](\d{1,2})$", raw)
        whole = re.sub(r"\D", "", raw[: decimals.start()] if decimals else raw)
        value = float(f"{whole}.{decimals.group(1)}" if decimals else whole)
        found.add(value * 1000 if thousands else value)
    return found


def apply_verdict(job: Job, answer: dict) -> None:
    labels = set(salary_config()["benefits"])
    job.offer_rating = answer["rating"] if answer.get("rating") in RATINGS else None
    job.benefits = [b for b in answer.get("benefits") or [] if b in labels]
    job.offer = {k: answer.get(k) or [] for k in ("reasons", "pros", "cons", "alerts")}
    job.offer |= {k: answer.get(k) for k in ("contract", "schedule")}
    # A salary the source did not give us is believed only if the figure is really in the posting.
    stated = [answer.get("salary_min"), answer.get("salary_max")]
    written = numbers_in(f"{job.title}\n{job.description_clean or ''}")
    if job.salary_monthly is None and any(stated) and all(v in written for v in stated if v):
        apply_salary(job, *stated, answer.get("salary_currency"), answer.get("salary_period"))


def market(session: Session) -> dict[str, dict]:
    """Median stated pay per level among your own offers (only with 5 or more)."""
    rows = session.exec(
        select(Job.seniority, Job.salary_monthly)
        .where(col(Job.discard_reason).is_(None), col(Job.salary_monthly).is_not(None))
    ).all()
    by_level: dict[str, list[float]] = {}
    for level, pay in rows:
        by_level.setdefault(level or "sin nivel", []).append(pay)
    return {level: {"median_monthly_pen": round(statistics.median(v)), "n": len(v)}
            for level, v in by_level.items() if len(v) >= 5}


def pending(session: Session) -> list[Job]:
    """Offers without a verdict: yours-country first, then best match."""
    jobs = session.exec(
        select(Job).where(col(Job.discard_reason).is_(None), col(Job.offer_rating).is_(None))
    ).all()
    cfg = load_ranking()
    return sorted(
        (j for j in jobs if len(j.description_clean or "") >= _MIN_TEXT),
        key=lambda j: (location_score(j, cfg)[0] >= cfg.location_scores["home"], j.match_score or 0),
        reverse=True,
    )


async def judge(session: Session, jobs: list[Job], medians: dict[str, dict]) -> int:
    payload = {
        "candidate": candidate_context(),
        "benefit_labels": salary_config()["benefits"],
        "jobs": [{
            "id": j.id, "title": j.title, "company": j.company, "location": j.location, "level": j.seniority,
            "stated_salary_pen_month": j.salary_monthly, "market": medians.get(j.seniority or "sin nivel"),
            "description": (j.description_clean or "")[:3500],
        } for j in jobs],
    }
    config_dir = get_settings().claude_batch_config_dir
    output = await run_skill("offer-batch", payload, _SCHEMA, model=load_ranking().batch_model, config_dir=config_dir)
    wanted = {j.id: j for j in jobs}
    saved = 0
    for answer in output.get("offers", []):
        job = wanted.pop(answer.get("id"), None)  # ids we did not send are ignored
        if job is None:
            continue
        apply_verdict(job, answer)
        session.add(job)
        saved += job.offer_rating is not None
    session.commit()
    return saved


async def run(limit: Optional[int] = None) -> None:
    cfg = load_ranking()
    state.update(status="running", done=0, total=0, error=None)
    try:
        with Session(engine) as session:
            ids = [j.id for j in pending(session)][:limit]
            medians = market(session)
        state["total"] = len(ids)
        batches = [ids[i:i + cfg.batch_size] for i in range(0, len(ids), cfg.batch_size)]
        gate = asyncio.Semaphore(cfg.concurrency.get("claude", 2))
        failures = 0

        async def one(batch: list[int]) -> None:
            nonlocal failures
            async with gate:
                if state["status"] != "running":
                    return
                try:
                    with Session(engine) as session:
                        jobs = session.exec(select(Job).where(col(Job.id).in_(batch))).all()
                        await judge(session, list(jobs), medians)
                    failures = 0
                    state["done"] += len(batch)
                except QuotaStop as exc:
                    logger.error("offers.quota_stop", error=str(exc))
                    state.update(status="stopped", error=str(exc))
                except Exception as exc:
                    logger.error("offers.batch_failed", first=batch[0], error=str(exc))
                    failures += 1
                    if failures >= 3:  # something is wrong: stop spending
                        state.update(status="error", error=str(exc)[:300])

        await asyncio.gather(*(one(b) for b in batches))
        if state["status"] == "running":
            state["status"] = "done"
    except Exception as exc:
        logger.error("offers.run_failed", error=str(exc))
        state.update(status="error", error=str(exc)[:300])


def start(limit: Optional[int] = None) -> bool:
    global _task
    if not claude_available() or (_task and not _task.done()):
        return False
    state.update(status="running", done=0, total=0, error=None)
    _task = asyncio.get_running_loop().create_task(run(limit))
    return True


def stop() -> None:
    if state["status"] == "running":
        state["status"] = "stopped"  # batches in flight finish; no new ones start
