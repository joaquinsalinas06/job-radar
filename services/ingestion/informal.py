"""Informal "we're hiring" posts, found by Claude with WebSearch."""
import structlog

from services.ingestion.base import BaseIngester, JobRaw
from services.llm.claude import claude_available, run_skill

logger = structlog.get_logger(__name__)

_STR = {"type": "string"}
_SCHEMA = {
    "type": "object",
    "properties": {"jobs": {"type": "array", "items": {
        "type": "object",
        "properties": {k: _STR for k in ("title", "company", "url", "description", "location", "apply_email")},
        "required": ["title", "company", "url", "description"],
    }}},
    "required": ["jobs"],
}


class InformalIngester(BaseIngester):
    name = "informal"
    base_url = "claude:job-scout"
    timeout = 600.0

    def __init__(self, queries: list[str]) -> None:
        self._queries = queries

    async def fetch(self) -> list[JobRaw]:
        if not claude_available():
            logger.warning("informal.claude_not_installed")
            return []
        output = await run_skill(
            "job-scout", {"queries": self._queries, "location": "Peru"}, _SCHEMA,
            tools=("WebSearch", "WebFetch"),
        )
        return [
            JobRaw(
                title=j["title"], company=j["company"], url=j["url"], source=self.name,
                description=j["description"], location=j.get("location") or None,
                apply_email=j.get("apply_email") or None,
            )
            for j in output.get("jobs", [])
            if j.get("title") and j.get("company") and j.get("url", "").startswith("http")
        ]
