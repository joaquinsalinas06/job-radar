"""Job boards and ATS platforms with a plain HTTP/JSON/RSS interface."""
import asyncio
import html
import random
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urljoin

import httpx
import structlog
from bs4 import BeautifulSoup
from sqlmodel import Session, select

from apps.api.config import get_settings
from apps.api.database import Job, engine
from services.ingestion.base import BaseIngester, JobRaw
from services.offers.salary import computrabajo_salary

logger = structlog.get_logger(__name__)

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; job-radar/1.0; personal use)"}


def _client() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=30.0, headers=_HEADERS, follow_redirects=True)


async def _polite_pause() -> None:
    await asyncio.sleep(random.uniform(0.5, 1.5))


def _stored_urls(source: str) -> set[str]:
    with Session(engine) as session:
        return set(session.exec(select(Job.url).where(Job.source == source)).all())


def _rss_date(value: str | None) -> datetime | None:
    try:
        return parsedate_to_datetime(value) if value else None
    except (TypeError, ValueError):
        return None


class _MultiTarget(BaseIngester):
    """Fetches several targets; one failing target does not lose the others."""

    targets: list

    async def fetch_target(self, client: httpx.AsyncClient, target) -> list[JobRaw]:
        raise NotImplementedError

    async def fetch(self) -> list[JobRaw]:
        results: dict[str, JobRaw] = {}
        failures: list[str] = []
        async with _client() as client:
            for target in self.targets:
                try:
                    for job in await self.fetch_target(client, target):
                        results.setdefault(job.url, job)
                except Exception as exc:
                    failures.append(f"{target}: {exc}")
                    logger.error(f"{self.name}.target_failed", target=str(target), error=str(exc))
                await _polite_pause()
        if failures and not results:
            raise RuntimeError("; ".join(failures)[:500])
        logger.info(f"{self.name}.fetched", total=len(results))
        return list(results.values())


class AshbyIngester(_MultiTarget):
    name = "ashby"
    base_url = "https://api.ashbyhq.com/posting-api/job-board/"

    def __init__(self, companies: list[str]) -> None:
        self.targets = companies

    async def fetch_target(self, client, company):
        response = await client.get(self.base_url + company)
        response.raise_for_status()
        return [
            JobRaw(
                title=j["title"], company=company.title(), url=j["jobUrl"], source=self.name,
                source_id=j["id"], description=j.get("descriptionHtml") or j.get("descriptionPlain") or "",
                location=j.get("location"), remote_type="remote" if j.get("isRemote") else None,
            )
            for j in response.json()["jobs"] if j.get("isListed", True)
        ]


class WeWorkRemotelyIngester(_MultiTarget):
    name = "weworkremotely"
    base_url = "https://weworkremotely.com/categories/remote-programming-jobs.rss"
    targets = ["https://weworkremotely.com/categories/remote-programming-jobs.rss"]

    async def fetch_target(self, client, url):
        response = await client.get(url)
        response.raise_for_status()
        jobs = []
        for item in ET.fromstring(response.content).iter("item"):
            company, _, title = (item.findtext("title") or "").partition(": ")
            jobs.append(JobRaw(
                title=title or company, company=company if title else "Unknown",
                url=item.findtext("link") or "", source=self.name,
                description=item.findtext("description") or "", location=item.findtext("region"),
                remote_type="remote", posted_at=_rss_date(item.findtext("pubDate")),
            ))
        return jobs


class GetOnBoardIngester(_MultiTarget):
    """Public API (attribution required): https://www.getonbrd.com"""

    name = "getonbrd"
    base_url = "https://www.getonbrd.com/api/v0/search/jobs"
    _SENIORITY = {1: "intern", 2: "junior", 3: "mid", 4: "senior", 5: "lead"}

    def __init__(self, queries: list[str]) -> None:
        self.targets = queries

    async def fetch_target(self, client, query):
        response = await client.get(
            self.base_url, params={"query": query, "per_page": 50, "expand": '["company"]'}
        )
        response.raise_for_status()
        jobs = []
        for item in response.json()["data"]:
            a = item["attributes"]
            countries = a.get("countries") or []
            remote = a.get("remote_modality")
            # On-site jobs in other countries are useless; keep Peru and truly remote ones.
            if "Peru" not in countries and remote != "fully_remote":
                continue
            company = ((a.get("company") or {}).get("data") or {}).get("attributes", {}).get("name")
            body = " ".join(a.get(k) or "" for k in ("projects", "functions", "description", "desirable", "benefits"))
            level = ((a.get("seniority") or {}).get("data") or {}).get("id")
            jobs.append(JobRaw(
                title=a["title"], company=company or "Unknown", url=item["links"]["public_url"],
                source=self.name, source_id=item["id"], description=body,
                location=", ".join(countries) or a.get("remote_zone"),
                remote_type={"fully_remote": "remote", "remote_local": "remote", "hybrid": "hybrid", "no_remote": "onsite"}.get(remote),
                seniority=self._SENIORITY.get(level),
                posted_at=datetime.fromtimestamp(a["published_at"], timezone.utc) if a.get("published_at") else None,
            ))
        return jobs


class SuccessFactorsIngester(_MultiTarget):
    """SAP SuccessFactors career sites expose RSS (Scotiabank, Globant...)."""

    name = "successfactors"
    base_url = "/services/rss/job/"

    def __init__(self, sites: list[dict]) -> None:
        self.targets = sites

    async def fetch_target(self, client, site):
        response = await client.get(
            site["url"].rstrip("/") + self.base_url,
            params={"locale": "es_ES", "keywords": f"({site.get('keywords', 'peru')})"},
        )
        response.raise_for_status()
        jobs = []
        for item in ET.fromstring(response.content).iter("item"):
            title = item.findtext("title") or ""
            match = re.search(r"\(([^()]*)\)\s*$", title)  # "Role (City, REG, PE)"
            location = match.group(1) if match else None
            if location and not location.rstrip().endswith("PE"):
                continue
            description = re.sub(r"data:image/[^\"']+", "", item.findtext("description") or "")
            jobs.append(JobRaw(
                title=title[: match.start()].strip() if match else title, company=site["company"],
                url=item.findtext("link") or "", source=self.name, description=description,
                location=location, posted_at=_rss_date(item.findtext("pubDate")),
            ))
        return jobs


class WorkdayIngester(_MultiTarget):
    """Any Workday tenant: {company, host, tenant, site}."""

    name = "workday"
    base_url = "https://{host}/wday/cxs/{tenant}/{site}"

    def __init__(self, sites: list[dict], search: str) -> None:
        self.targets = sites
        self._search = search

    async def fetch_target(self, client, site):
        root = self.base_url.format(**site)
        response = await client.post(
            f"{root}/jobs", json={"appliedFacets": {}, "limit": 20, "offset": 0, "searchText": self._search}
        )
        response.raise_for_status()
        jobs = []
        for posting in response.json()["jobPostings"]:
            await _polite_pause()
            detail = await client.get(root + posting["externalPath"])
            detail.raise_for_status()
            info = detail.json()["jobPostingInfo"]
            jobs.append(JobRaw(
                title=info["title"], company=site["company"], url=info["externalUrl"], source=self.name,
                description=info.get("jobDescription") or "", location=info.get("location"),
            ))
        return jobs


class ComputrabajoIngester(_MultiTarget):
    """Walks several result pages; opens only postings that are not stored yet."""

    name = "computrabajo"
    base_url = "https://pe.computrabajo.com"
    timeout = 1800.0

    def __init__(self, queries: list[str], pages_per_term: int = 5, max_details: int = 800,
                 known: set[str] | None = None) -> None:
        self.targets = queries
        self._pages = pages_per_term
        self._budget = max_details
        self._known = known if known is not None else _stored_urls("computrabajo")
        self._blocked = False
        # Stop opening details well before the pipeline timeout, so what was read is not lost.
        self._deadline = time.monotonic() + self.timeout * 0.85

    async def _get(self, client, url: str):
        response = await client.get(url)
        if response.status_code in (403, 429):
            self._blocked = True
            logger.warning("computrabajo.blocked", status=response.status_code, hint="stopping this source")
        response.raise_for_status()
        return BeautifulSoup(response.text, "html.parser")

    async def fetch_target(self, client, query):
        slug = quote("-".join(query.lower().split()))
        jobs: list[JobRaw] = []
        try:
            for number in range(1, self._pages + 1):
                if self._blocked or time.monotonic() > self._deadline:
                    break
                await _polite_pause()
                page = await self._get(client, f"{self.base_url}/trabajo-de-{slug}?p={number}")
                cards = page.select("article.box_offer")
                if not cards:
                    if number == 1:
                        logger.warning("computrabajo.no_cards", query=query, hint="layout change or block")
                    break
                for card in cards:
                    if job := await self._read_card(client, card):
                        jobs.append(job)
        except httpx.HTTPError as exc:
            if not jobs:
                raise
            logger.error("computrabajo.partial", query=query, error=str(exc))
        return jobs

    async def _read_card(self, client, card) -> JobRaw | None:
        link = card.select_one("a.js-o-link")
        if not link:
            return None
        url = urljoin(self.base_url, link["href"].split("#")[0])
        company = card.select_one("a[offer-grid-article-company-url]")
        # the company rating ("4,4") shares the markup with the city
        places = [s.get_text(strip=True) for s in card.select("p.fs16.fc_base.mt5 span.mr10")]
        text = card.get_text(" ", strip=True)
        salary = computrabajo_salary(text)
        modality = "hybrid" if "Presencial y remoto" in text else "remote" if re.search(r"\bRemoto\b", text) else None
        job = JobRaw(
            title=link.get_text(strip=True),
            company=company.get_text(strip=True) if company else "Confidencial",
            url=url, source=self.name, description="",
            location=next((p for p in places if re.search(r"[A-Za-zÁÉÍÓÚáéíóúñ]{3}", p)), None) or "Peru",
            remote_type=modality,
            salary_min=salary[0] if salary else None,
            salary_currency=salary[1] if salary else None,
            salary_period=salary[2] if salary else None,
        )
        if url in self._known:
            job.listing_only = True
            return job
        if self._budget <= 0 or self._blocked or time.monotonic() > self._deadline:
            return None
        self._budget -= 1
        self._known.add(url)
        await _polite_pause()
        page = await self._get(client, url)
        job.description = str(page.select_one("div[div-link='oferta']") or page.select_one("main") or page)
        return job

class JoobleIngester(_MultiTarget):
    """Official API; needs JOOBLE_API_KEY in .env."""

    name = "jooble"
    base_url = "https://jooble.org/api/"

    def __init__(self, queries: list[str], location: str) -> None:
        self.targets = queries
        self._location = location

    async def fetch(self):
        if not get_settings().jooble_api_key:
            logger.warning("jooble.no_api_key", hint="set JOOBLE_API_KEY in .env")
            return []
        return await super().fetch()

    async def fetch_target(self, client, query):
        response = await client.post(
            self.base_url + get_settings().jooble_api_key,
            json={"keywords": query, "location": self._location},
        )
        if response.status_code != 200:  # never echo the URL: it contains the key
            raise RuntimeError(f"Jooble HTTP {response.status_code}")
        return [
            JobRaw(
                title=html.unescape(j.get("title", "")), company=j.get("company") or "Confidencial",
                url=j["link"], source=self.name, description=j.get("snippet", ""), location=j.get("location"),
            )
            for j in response.json().get("jobs", [])
        ]


class RedditIngester(_MultiTarget):
    """Official OAuth API; needs a personal "script" app (REDDIT_CLIENT_ID/SECRET)."""

    name = "reddit"
    base_url = "https://oauth.reddit.com"
    _HIRING = re.compile(r"\[hiring\]|estamos buscando|buscamos|we.re hiring|se busca|vacante", re.I)

    def __init__(self, subreddits: list[str]) -> None:
        self.targets = subreddits
        self._token = ""

    async def fetch(self):
        settings = get_settings()
        if not (settings.reddit_client_id and settings.reddit_client_secret):
            logger.warning("reddit.no_credentials", hint="set REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET")
            return []
        async with _client() as client:
            response = await client.post(
                "https://www.reddit.com/api/v1/access_token",
                data={"grant_type": "client_credentials"},
                auth=(settings.reddit_client_id, settings.reddit_client_secret),
            )
            response.raise_for_status()
            self._token = response.json()["access_token"]
        return await super().fetch()

    async def fetch_target(self, client, subreddit):
        response = await client.get(
            f"{self.base_url}/r/{subreddit}/new", params={"limit": 50},
            headers={"Authorization": f"Bearer {self._token}"},
        )
        response.raise_for_status()
        posts = (child["data"] for child in response.json()["data"]["children"])
        return [
            JobRaw(
                title=p["title"][:200], company=f"r/{subreddit}", source=self.name,
                url=f"https://www.reddit.com{p['permalink']}", description=p.get("selftext", ""),
                posted_at=datetime.fromtimestamp(p["created_utc"], timezone.utc),
            )
            for p in posts if self._HIRING.search(p["title"])
        ]
