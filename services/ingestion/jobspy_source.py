"""LinkedIn (public guest pages, no account) and Indeed Peru through python-jobspy."""
import asyncio
import re
import time

import httpx
import structlog
from bs4 import BeautifulSoup

from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)


def _text(value: object) -> str:
    # pandas uses NaN (which is != itself) for missing values
    return "" if value is None or value != value else str(value)


def _number(value: object) -> float | None:
    text = _text(value)
    return float(text) if text else None


_GUEST_POSTING = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/"
_BROWSER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)


def parse_linkedin_posting(html: str) -> str:
    node = BeautifulSoup(html, "html.parser").select_one("div.show-more-less-html__markup, div.description__text")
    return node.get_text("\n", strip=True) if node else ""


async def fill_linkedin_descriptions(jobs: list[JobRaw], pause: float = 1.5) -> None:
    """JobSpy often returns LinkedIn postings without text; ask the public page again, slowly."""
    async with httpx.AsyncClient(timeout=20.0, headers={"User-Agent": _BROWSER_AGENT}, follow_redirects=True) as client:
        for job in jobs:
            match = re.search(r"(\d{6,})", job.url)
            if job.description or not match:
                continue
            await asyncio.sleep(pause)
            try:
                response = await client.get(_GUEST_POSTING + match.group(1))
                if response.status_code in (429, 999):
                    logger.warning("linkedin.detail_rate_limited", status=response.status_code)
                    return
                response.raise_for_status()
                job.description = parse_linkedin_posting(response.text)
            except httpx.HTTPError as exc:
                logger.error("linkedin.detail_failed", url=job.url, error=str(exc))


class JobSpyIngester(BaseIngester):
    base_url = "python-jobspy"
    timeout = 1500.0

    def __init__(self, site: str, search: dict, results_per_term: int) -> None:
        self.name = site
        self._terms = search["terms"]
        self._location = search["location"]
        self._country = search.get("country", "peru")
        self._hours_old = search.get("hours_old", 336)
        self._results = results_per_term

    def _scrape(self, term: str) -> list[JobRaw]:
        from jobspy import scrape_jobs

        frame = scrape_jobs(
            site_name=[self.name], search_term=term, location=self._location,
            country_indeed=self._country, results_wanted=self._results, hours_old=self._hours_old,
            linkedin_fetch_description=True, description_format="markdown", verbose=0,
        )
        jobs = []
        for row in frame.to_dict("records"):
            if not _text(row.get("job_url")):
                continue
            jobs.append(JobRaw(
                title=_text(row.get("title")), company=_text(row.get("company")) or "Confidencial",
                url=_text(row.get("job_url")), source=self.name, source_id=_text(row.get("id")),
                description=_text(row.get("description")), location=_text(row.get("location")),
                remote_type="remote" if row.get("is_remote") is True else None,
                salary_min=_number(row.get("min_amount")), salary_max=_number(row.get("max_amount")),
                salary_currency=_text(row.get("currency")) or None,
                salary_period={"yearly": "year", "monthly": "month", "hourly": "hour"}.get(_text(row.get("interval"))),
            ))
        return jobs

    async def fetch(self) -> list[JobRaw]:
        results: dict[str, JobRaw] = {}
        failures: list[str] = []
        deadline = time.monotonic() + self.timeout * 0.5  # leave room for the missing descriptions
        for term in self._terms:
            if time.monotonic() > deadline:
                logger.warning("jobspy.time_budget_reached", site=self.name, collected=len(results))
                break
            try:
                for job in await asyncio.to_thread(self._scrape, term):
                    results.setdefault(job.url, job)
            except Exception as exc:
                failures.append(f"{term}: {exc}")
                logger.error("jobspy.failed", site=self.name, term=term, error=str(exc))
                break  # most likely rate limited: stop instead of insisting
            await asyncio.sleep(3)
        if failures and not results:
            raise RuntimeError("; ".join(failures)[:500])
        if self.name == "linkedin":
            await fill_linkedin_descriptions(list(results.values()))
        logger.info("jobspy.fetched", site=self.name, total=len(results))
        return list(results.values())
