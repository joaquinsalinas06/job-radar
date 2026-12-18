"""Bumeran Perú. Its search is behind Cloudflare, which blocks headless browsers, so this browses it
in a normal (minimised) window with the app's own profile and reads what the page itself loads.
Nothing is disguised: a check is shown to the user to solve; an outright block stops the source."""
import asyncio
import random
import re
import unicodedata
from datetime import datetime, timezone
from urllib.parse import quote

import structlog

from services.browser.session import browser_context, minimize, wait_for_human
from services.ingestion.base import BaseIngester, JobRaw

logger = structlog.get_logger(__name__)

_SITE = "https://www.bumeran.com.pe"
_MODALITY = {"presencial": "onsite", "híbrido": "hybrid", "hibrido": "hybrid", "remoto": "remote"}


def _slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")


async def _is_check(page) -> bool:
    return any(mark in await page.title() for mark in ("Just a moment", "Un momento"))


def parse_bumeran(items: list[dict]) -> list[JobRaw]:
    jobs = []
    for item in items:
        title, number = (item.get("titulo") or "").strip(), item.get("id")
        if not title or not number:
            continue
        company = (item.get("empresa") or "").strip() or "Confidencial"
        try:
            posted = datetime.strptime(item.get("fechaPublicacion") or "", "%d-%m-%Y").replace(tzinfo=timezone.utc)
        except ValueError:
            posted = None
        place = (item.get("localizacion") or "").strip()
        jobs.append(JobRaw(
            title=title, company=company, source="bumeran", source_id=str(number),
            url=f"{_SITE}/empleos/{_slug(title + ' ' + company)}-{number}.html",
            description=item.get("detalle") or "", posted_at=posted,
            location=f"{place}, Peru" if place else "Peru",
            remote_type=_MODALITY.get((item.get("modalidadTrabajo") or "").strip().lower()),
        ))
    return jobs


class BumeranIngester(BaseIngester):
    name = "bumeran"
    base_url = _SITE
    timeout = 1500.0

    def __init__(self, queries: list[str], pages_per_term: int = 3) -> None:
        self._queries = queries
        self._pages = pages_per_term

    async def _search(self, page, url: str):
        """The page's own search response. If Cloudflare shows a check, the user solves it and it retries."""
        for attempt in (1, 2):
            try:
                async with page.expect_response(lambda r: "/api/avisos/searchV2" in r.url, timeout=30_000) as caught:
                    await page.goto(url, timeout=60_000)
                return await caught.value
            except Exception:
                if attempt == 2 or not await _is_check(page) or not await wait_for_human(
                    page.context, page, _is_check, "Bumeran pide una verificación. Te abrí la ventana."
                ):
                    raise

    async def fetch(self) -> list[JobRaw]:
        results: dict[str, JobRaw] = {}
        async with browser_context() as context:
            page = context.pages[0] if context.pages else await context.new_page()
            await minimize(context, page)
            try:
                for query in self._queries:
                    for number in range(1, self._pages + 1):
                        url = f"{_SITE}/empleos-busqueda-{quote(_slug(query))}.html" + (f"?page={number}" if number > 1 else "")
                        response = await self._search(page, url)
                        if response.status != 200:
                            raise RuntimeError(f"Bumeran respondió {response.status}")
                        found = parse_bumeran((await response.json()).get("content") or [])
                        for job in found:
                            results.setdefault(job.source_id, job)
                        if not found:
                            break
                        await asyncio.sleep(random.uniform(2.0, 4.0))
            except Exception as exc:
                blocked = await _is_check(page) or "Cloudflare" in await page.title()
                reason = "Cloudflare pidió una verificación o bloqueó la visita" if blocked else str(exc)[:200]
                logger.error("bumeran.stopped", reason=reason, collected=len(results))
                if not results:
                    raise RuntimeError(reason) from exc
        logger.info("bumeran.fetched", total=len(results))
        return list(results.values())
