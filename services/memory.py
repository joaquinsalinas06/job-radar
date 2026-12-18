"""What the system has learned about you: knowledge/memoria.md, rewritten from feedback."""
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog
import yaml
from sqlmodel import Session, col, select

from apps.api.config import get_settings
from apps.api.database import Feedback, Job
from services.llm.claude import claude_available, run_skill
from services.ranking_config import load_ranking, memory_overrides

logger = structlog.get_logger(__name__)

_SCHEMA = {
    "type": "object",
    "properties": {
        "memory": {"type": "string"},
        "summary": {"type": "string"},
        "weights": {"type": ["object", "null"], "additionalProperties": {"type": "number"}},
        "relevance_threshold": {"type": ["number", "null"]},
    },
    "required": ["memory", "summary"],
}


def memory_path() -> Path:
    return Path(get_settings().knowledge_dir) / "memoria.md"


def history_dir() -> Path:
    return Path(get_settings().data_dir) / "memory_history"


def read_memory() -> str:
    path = memory_path()
    return path.read_text(encoding="utf-8") if path.exists() else ""


def write_memory(content: str) -> None:
    """Every previous version is kept so any change can be reverted."""
    path = memory_path()
    if path.exists():
        history_dir().mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
        (history_dir() / f"{stamp}.md").write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    path.write_text(content, encoding="utf-8")


def history() -> list[dict]:
    return [
        {"id": p.name, "content": p.read_text(encoding="utf-8")}
        for p in sorted(history_dir().glob("*.md"), reverse=True)[:20]
    ]


def _bounded_overrides(output: dict, current: dict) -> dict:
    """The model proposes; these bounds keep one bad answer from wrecking the ranking."""
    overrides = dict(current)
    cfg = load_ranking()
    changes = output.get("weights") or {}
    if changes:
        weights = dict(cfg.weights)
        for key, value in changes.items():
            if key in weights:
                low, high = max(0.0, weights[key] - 0.1), weights[key] + 0.1
                weights[key] = round(min(high, max(low, float(value))), 4)
        overrides["weights"] = weights
    threshold = output.get("relevance_threshold")
    if threshold is not None:
        overrides["relevance_threshold"] = round(min(0.8, max(0.1, float(threshold))), 3)
    return overrides


async def update_memory(session: Session) -> Optional[str]:
    """Folds unprocessed feedback into memoria.md. Returns a summary, or None if nothing to do."""
    pending = session.exec(select(Feedback).where(col(Feedback.processed).is_(False))).all()
    if not pending or not claude_available():
        return None
    items = []
    for entry in pending:
        job = session.get(Job, entry.job_id)
        if job:
            items.append({"signal": entry.signal, "comment": entry.comment, "title": job.title,
                          "company": job.company, "category": job.category,
                          "remote": job.remote_type, "location": job.location})
    cfg = load_ranking()
    output = await run_skill("memory-update", {
        "memory": read_memory().split("```yaml")[0],
        "feedback": items,
        "ranking": {"weights": cfg.weights, "relevance_threshold": cfg.relevance_threshold},
    }, _SCHEMA)

    content = output["memory"].split("```")[0].strip() + "\n"
    if overrides := _bounded_overrides(output, memory_overrides()):
        content += "\n```yaml\n" + yaml.safe_dump(overrides, allow_unicode=True) + "```\n"
    write_memory(content)
    for entry in pending:
        entry.processed = True
        session.add(entry)
    session.commit()
    logger.info("memory.updated", feedback=len(items))
    return output["summary"]
