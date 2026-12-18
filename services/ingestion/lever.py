import httpx
import structlog

from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)

_BASE = "https://api.lever.co/v0/postings/{company}"


class LeverIngester(BaseIngester):
    name = "lever"
    base_url = _BASE

    def __init__(self, companies: list[str]) -> None:
        self._companies = companies

    async def fetch(self) -> list[JobRaw]:
        results: list[JobRaw] = []

        async with httpx.AsyncClient(timeout=30.0) as client:
            for company in self._companies:
                url = self.base_url.format(company=company)
                try:
                    response = await client.get(url, params={"mode": "json"})
                    if response.status_code == 404:
                        logger.info("lever.company_not_found", company=company)
                        continue
                    response.raise_for_status()
                    jobs = response.json()
                except httpx.HTTPStatusError as exc:
                    logger.error("lever.http_error", company=company, status=exc.response.status_code)
                    continue
                except Exception as exc:
                    logger.error("lever.fetch_error", company=company, error=str(exc))
                    continue

                for job in jobs:
                    description = ""
                    if lists := job.get("lists"):
                        description = " ".join(
                            item.get("content", "") for lst in lists for item in (lst.get("content", []) if isinstance(lst.get("content"), list) else [{"content": lst.get("content", "")}])
                        )
                    if not description:
                        description = job.get("descriptionPlain", "") or job.get("description", "")

                    results.append(
                        JobRaw(
                            title=job.get("text", ""),
                            company=company.title(),
                            url=job.get("hostedUrl", "") or job.get("applyUrl", ""),
                            description=description,
                            source=self.name,
                            source_id=job.get("id", ""),
                            location=(job.get("categories") or {}).get("location"),
                            posted_at=None,
                        )
                    )

                logger.info("lever.company_fetched", company=company, count=len(jobs))

        logger.info("lever.fetched", total=len(results))
        return results
