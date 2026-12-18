import asyncio
from datetime import datetime

import httpx
import structlog

from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)

_RELEVANT_TAGS = {"python", "fastapi", "react", "typescript", "node", "django", "golang", "rust"}


class RemoteOKIngester(BaseIngester):
    name = "remoteok"
    base_url = "https://remoteok.com/api"

    def __init__(self, tags: list[str] | None = None) -> None:
        self._tags = {t.lower() for t in (tags or _RELEVANT_TAGS)}

    async def fetch(self) -> list[JobRaw]:
        headers = {"User-Agent": "JobIntelligence/1.0 (personal job search tool)"}
        async with httpx.AsyncClient(timeout=30.0, headers=headers) as client:
            await asyncio.sleep(10)  # RemoteOK rate limit
            response = await client.get(self.base_url)
            response.raise_for_status()

        data = response.json()
        # first item is a metadata/legal notice dict, skip it
        jobs = [item for item in data if isinstance(item, dict) and "position" in item]

        results: list[JobRaw] = []
        for job in jobs:
            job_tags = {t.lower() for t in job.get("tags", [])}
            if not job_tags.intersection(self._tags):
                continue

            posted_at = None
            if date_str := job.get("date"):
                try:
                    posted_at = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
                except ValueError:
                    pass

            results.append(
                JobRaw(
                    title=job.get("position", ""),
                    company=job.get("company", ""),
                    url=job.get("url", "") or f"https://remoteok.io/remote-jobs/{job.get('id', '')}",
                    description=job.get("description", "") or job.get("tags_str", ""),
                    source=self.name,
                    source_id=str(job.get("id", "")),
                    posted_at=posted_at,
                )
            )

        logger.info("remoteok.fetched", total=len(jobs), matched=len(results))
        return results
