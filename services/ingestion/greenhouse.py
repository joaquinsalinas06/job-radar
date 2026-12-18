import html

import httpx
import structlog

from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)

_BASE = "https://boards-api.greenhouse.io/v1/boards/{company}/jobs"


class GreenhouseIngester(BaseIngester):
    name = "greenhouse"
    base_url = _BASE

    def __init__(self, companies: list[str]) -> None:
        self._companies = companies

    async def fetch(self) -> list[JobRaw]:
        results: list[JobRaw] = []

        async with httpx.AsyncClient(timeout=30.0) as client:
            for company in self._companies:
                url = self.base_url.format(company=company)
                try:
                    response = await client.get(url, params={"content": "true"})
                    if response.status_code == 404:
                        logger.info("greenhouse.company_not_found", company=company)
                        continue
                    response.raise_for_status()
                    data = response.json()
                except httpx.HTTPStatusError as exc:
                    logger.error("greenhouse.http_error", company=company, status=exc.response.status_code)
                    continue
                except Exception as exc:
                    logger.error("greenhouse.fetch_error", company=company, error=str(exc))
                    continue

                for job in data.get("jobs", []):
                    results.append(
                        JobRaw(
                            title=job.get("title", ""),
                            company=company.title(),
                            url=job.get("absolute_url", ""),
                            # Greenhouse sends the HTML entity-escaped (&lt;p&gt;)
                            description=html.unescape(job.get("content") or ""),
                            source=self.name,
                            source_id=str(job.get("id", "")),
                            location=(job.get("location") or {}).get("name"),
                            posted_at=None,
                        )
                    )

                logger.info("greenhouse.company_fetched", company=company, count=len(data.get("jobs", [])))

        logger.info("greenhouse.fetched", total=len(results))
        return results
