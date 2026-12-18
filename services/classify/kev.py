"""Kev (local decision model): "is this posting about my career?" for every job."""
import hashlib
from pathlib import Path
from typing import Optional

import frontmatter
import httpx
import structlog
import yaml

from apps.api.config import get_settings
from apps.api.database import Job

logger = structlog.get_logger(__name__)

_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "classifier.yaml"
_SENIORITY_BY_LEVEL = ("intern", "junior", "mid", "senior", "lead")


def candidate_context(knowledge_dir: Optional[str] = None) -> str:
    """What Kev knows about the user: profile.md plus the learned memoria.md."""
    base = Path(knowledge_dir or get_settings().knowledge_dir)
    parts: list[str] = []
    profile = base / "profile.md"
    if profile.exists():
        post = frontmatter.load(str(profile))
        for key in ("preferred_roles", "preferred_stack", "target_seniority", "target_remote", "location"):
            if post.metadata.get(key):
                parts.append(f"{key}: {post.metadata[key]}")
        parts.append(post.content.strip())
    memory = base / "memoria.md"
    if memory.exists():
        parts.append(memory.read_text(encoding="utf-8").split("```yaml")[0].strip())
    return "\n".join(p for p in parts if p)[:3000]


def load_classifier_config() -> dict:
    return yaml.safe_load(_CONFIG_PATH.read_text(encoding="utf-8"))


def fingerprint(context: str) -> str:
    """Changes when your profile, memory or questions change, so jobs get re-asked."""
    raw = context + _CONFIG_PATH.read_text(encoding="utf-8")
    return "kev:" + hashlib.sha256(raw.encode()).hexdigest()[:10]


async def is_available() -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            return (await client.get(f"{get_settings().kev_url}/v1/models")).status_code == 200
    except httpx.HTTPError:
        return False


def _work_mode(choice: Optional[str]) -> Optional[str]:
    return choice if choice in ("remote", "hybrid", "onsite") else None


async def classify(job: Job, context: str, client: httpx.AsyncClient, config: dict) -> dict:
    """Returns {relevance, category, seniority, work_mode} for one job. Raises on HTTP errors."""
    state = (
        f"CANDIDATE:\n{context}\n\nJOB POSTING:\nTitle: {job.title}\nCompany: {job.company}\n"
        f"Location: {job.location or 'unknown'}\n{(job.description_clean or '')[:config['description_chars']]}"
    )
    response = await client.post(
        f"{get_settings().kev_url}/v1/systemone",
        json={"model": "kev-latest", "state": state, "questions": config["questions"]},
    )
    response.raise_for_status()
    answers = response.json()["answers"]
    level = round(answers["seniority"]["score"]) if "seniority" in answers else None
    return {
        "relevance": float(answers["relevant"]["noul"]),
        "category": answers.get("category", {}).get("choice"),
        "work_mode": _work_mode(answers.get("work_mode", {}).get("choice")),
        "seniority": _SENIORITY_BY_LEVEL[level] if level is not None and 0 <= level < 5 else None,
    }
