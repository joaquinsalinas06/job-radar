from datetime import datetime

import httpx
import structlog

from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)

_BASE = "https://remotive.com/api/remote-jobs"
_PAGE_SIZE = 100


class RemotiveIngester(BaseIngester):
    name = "remotive"
    base_url = _BASE

    def __init__(self, category: str = "software-dev") -> None:
        self._category = category

    async def fetch(self) -> list[JobRaw]:
        results: list[JobRaw] = []
        offset = 0

        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                response = await client.get(
                    self.base_url,
                    params={
                        "category": self._category,
                        "limit": _PAGE_SIZE,
                        "offset": offset,
                    },
                )
                response.raise_for_status()
                data = response.json()
                jobs = data.get("jobs", [])
                if not jobs:
                    break

                for job in jobs:
                    posted_at = None
                    if date_str := job.get("publication_date"):
                        try:
                            posted_at = datetime.fromisoformat(date_str)
                        except ValueError:
                            pass

                    results.append(
                        JobRaw(
                            title=job.get("title", ""),
                            company=job.get("company_name", ""),
                            url=job.get("url", ""),
                            description=job.get("description", ""),
                            source=self.name,
                            source_id=str(job.get("id", "")),
                            posted_at=posted_at,
                        )
                    )

                if len(jobs) < _PAGE_SIZE:
                    break
                offset += _PAGE_SIZE

        logger.info("remotive.fetched", count=len(results), category=self._category)
        return results
