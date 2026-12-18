"""LinkedIn with the account logged into the app's browser: job search and "we're hiring" posts.
Slow on purpose, with low caps. A login or verification screen is shown to the user to solve; a rate
limit stops the source."""
import asyncio
import hashlib
import random
import re
import time
from itertools import zip_longest
from urllib.parse import quote

import structlog
from sqlmodel import Session, select

from apps.api.config import get_settings
from apps.api.database import Job, engine
from services.browser.session import browser_context, minimize, wait_for_human
from services.ingestion.base import BaseIngester, JobRaw
from services.llm.claude import claude_available, run_skill
from services.ranking_config import load_ranking

logger = structlog.get_logger(__name__)

_SITE = "https://www.linkedin.com"
_PERU = "102927786"  # LinkedIn geoId
_STOP = ("/checkpoint/", "/authwall", "/login", "/uas/")
_END_OF_DESCRIPTION = ("Configurar alerta", "Acerca de la empresa", "Set alert for", "About the company",
                       "Más empleos", "Buscas un empleo similar")
_MODALITY = {"En remoto": "remote", "Remoto": "remote", "Híbrido": "hybrid", "Presencial": "onsite"}
_POSTS_SCHEMA = {
    "type": "object",
    "properties": {"jobs": {"type": "array", "items": {
        "type": "object",
        "properties": {"n": {"type": "integer"}, "title": {"type": "string"}, "company": {"type": "string"},
                       "location": {"type": ["string", "null"]}, "apply_email": {"type": ["string", "null"]}},
        "required": ["n", "title", "company"],
    }}},
    "required": ["jobs"],
}


class Blocked(RuntimeError):
    pass


def _asks_for_you(url: str) -> bool:
    return any(mark in url for mark in _STOP)


def _take_turns(per_term: list[list[str]]) -> list[str]:
    """One from each search in turn, so the cap does not leave the last terms with nothing."""
    return [item for row in zip_longest(*per_term) for item in row if item]


def parse_posting_text(text: str) -> dict | None:
    """The job page as plain text: company, title, "place · when", …, "Acerca del empleo", body."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    marker = next((m for m in ("Acerca del empleo", "About the job") if m in text), None)
    if len(lines) < 3 or not marker:
        return None
    body = text[text.index(marker) + len(marker):]
    for end in _END_OF_DESCRIPTION:
        body = body.split(end)[0]
    head = lines[: lines.index(marker) if marker in lines else 12]
    return {
        "company": lines[0], "title": lines[1], "location": lines[2].split("·")[0].strip(),
        "remote_type": next((_MODALITY[line] for line in head if line in _MODALITY), None),
        "description": body.strip(),
    }


def _known_ids() -> set[str]:
    with Session(engine) as session:
        urls = session.exec(select(Job.url).where(Job.source == "linkedin")).all()
    return {m.group(1) for url in urls if (m := re.search(r"/jobs/view/(\d+)", url))}


def watch_url(entry: str) -> str:
    """A phrase becomes a newest-first post search; a profile or company URL becomes its posts."""
    if not entry.startswith("http"):
        return f'{_SITE}/search/results/content/?keywords={quote(entry)}&sortBy=%22date_posted%22'
    entry = entry.split("?")[0].rstrip("/")
    if "/company/" in entry:
        return entry if entry.endswith("/posts") else entry + "/posts/"
    return entry if "/recent-activity" in entry else entry + "/recent-activity/all/"


class LinkedInSessionIngester(BaseIngester):
    name = "linkedin"
    base_url = _SITE
    timeout = 2400.0  # includes up to 10 minutes waiting for the user to solve a verification

    def __init__(self, terms: list[str], pages_per_term: int = 2, max_details: int = 150,
                 posts: list[str] | None = None, pause: tuple[float, float] = (3.0, 6.0)) -> None:
        self._terms = terms
        self._pages = pages_per_term
        self._budget = max_details
        self._posts = posts or []
        self._pause = pause

    async def _visit(self, page, url: str) -> None:
        await asyncio.sleep(random.uniform(*self._pause))
        await self._open(page, url)
        if _asks_for_you(page.url):
            async def still_blocked(p) -> bool:
                return _asks_for_you(p.url)

            if not await wait_for_human(page.context, page, still_blocked,
                                        "LinkedIn pide que verifiques o inicies sesión. Te abrí la ventana."):
                raise Blocked("Nadie resolvió la verificación de LinkedIn en 10 minutos")
            await self._open(page, url)
            if _asks_for_you(page.url):
                raise Blocked("LinkedIn volvió a pedir verificación")
        await page.wait_for_timeout(3_000)

    async def _open(self, page, url: str) -> None:
        response = await page.goto(url, timeout=60_000)
        if response and response.status in (429, 999):
            raise Blocked("LinkedIn limitó las visitas: se detiene y se reintenta otro día")

    async def fetch(self) -> list[JobRaw]:
        jobs: list[JobRaw] = []
        deadline = time.monotonic() + 1500
        async with browser_context() as context:
            page = context.pages[0] if context.pages else await context.new_page()
            await minimize(context, page)
            await self._visit(page, f"{_SITE}/feed/")  # without a session, this asks the user to log in
            posts: list[dict] = []
            try:
                posts = await self._read_posts(page, deadline)  # first: the cheapest and most perishable
                await self._read_jobs(page, jobs, deadline)
            except Exception as exc:
                logger.error("linkedin_session.stopped", reason=str(exc)[:200], jobs=len(jobs), posts=len(posts))
                if not jobs and not posts:
                    raise
        jobs += await self._from_posts(posts)
        logger.info("linkedin_session.fetched", total=len(jobs))
        return jobs

    async def _read_jobs(self, page, jobs: list[JobRaw], deadline: float) -> None:
        known = _known_ids()
        per_term: list[list[str]] = []
        for term in self._terms:
            found: list[str] = []
            per_term.append(found)
            for number in range(self._pages):
                if time.monotonic() > deadline:
                    break
                await self._visit(page, f"{_SITE}/jobs/search-results/?keywords={quote(term)}&geoId={_PERU}&start={number * 25}")
                ids = re.findall(r'componentkey="job-card-component-ref-(\d+)"', await page.content())
                fresh = [i for i in dict.fromkeys(ids) if i not in known]
                known.update(fresh)
                found += fresh
                if not ids:
                    break
        for job_id in _take_turns(per_term)[: self._budget]:
            if time.monotonic() > deadline:
                return
            url = f"{_SITE}/jobs/view/{job_id}"
            await self._visit(page, url + "/")
            data = parse_posting_text(await page.inner_text("main"))
            if not data:
                logger.warning("linkedin_session.unreadable", job=job_id)
                continue
            jobs.append(JobRaw(url=url, source=self.name, source_id=f"li-{job_id}", **data))

    async def _read_posts(self, page, deadline: float) -> list[dict]:
        posts: dict[str, dict] = {}
        for entry in self._posts:
            if time.monotonic() > deadline:
                break
            await self._visit(page, watch_url(entry))
            for _ in range(3):
                await page.mouse.wheel(0, 2500)
                await page.wait_for_timeout(2_000)
            for post in await page.evaluate(_POSTS_JS):
                key = hashlib.sha1(post["text"].encode()).hexdigest()[:16]
                if post["urn"]:
                    url = f"{_SITE}/feed/update/{post['urn']}/"
                else:
                    url = f"{post['profile'] or watch_url(entry)}#post-{key}"
                posts.setdefault(key, {"author": post["author"], "text": post["text"][:3000], "url": url})
        return list(posts.values())

    async def _from_posts(self, posts: list[dict]) -> list[JobRaw]:
        with Session(engine) as session:
            seen = set(session.exec(select(Job.url).where(Job.source == "linkedin_post")).all())
        posts = [p for p in posts if p["url"] not in seen]
        if not posts or not claude_available():
            return []
        jobs: list[JobRaw] = []
        for start in range(0, len(posts), 10):
            chunk = posts[start:start + 10]
            try:
                output = await run_skill(
                    "post-jobs", {"posts": [{"n": i, "author": p["author"], "text": p["text"]} for i, p in enumerate(chunk)]},
                    _POSTS_SCHEMA, model=load_ranking().batch_model, config_dir=get_settings().claude_batch_config_dir,
                )
            except Exception as exc:
                logger.error("linkedin_session.posts_failed", error=str(exc))
                break
            for item in output.get("jobs", []):
                if not 0 <= item.get("n", -1) < len(chunk):
                    continue
                post = chunk[item["n"]]
                email = item.get("apply_email")
                jobs.append(JobRaw(
                    title=item["title"], company=item["company"], url=post["url"], source="linkedin_post",
                    description=post["text"],  # the post as written, not a rewrite
                    location=item.get("location"),
                    apply_email=email if email and email in post["text"] else None,
                ))
        return jobs


_POSTS_JS = """() => [...document.querySelectorAll('[role="listitem"], div.feed-shared-update-v2')].map(item => {
  const body = item.querySelector('[data-testid="expandable-text-box"], .update-components-text');
  if (!body) return null;
  const urn = (item.outerHTML.match(/urn(?::|%3A)li(?::|%3A)(?:activity|ugcPost|share)(?::|%3A)\\d+/) || [''])[0];
  const link = item.querySelector('a[href*="/in/"], a[href*="/company/"]');
  const lines = item.innerText.split('\\n').map(s => s.trim()).filter(Boolean);
  return { text: body.innerText.trim(), urn: decodeURIComponent(urn), profile: link ? link.href.split('?')[0] : '',
           author: lines.find(s => s !== 'Publicación en el feed' && !s.startsWith('+')) || '' };
}).filter(Boolean)"""
