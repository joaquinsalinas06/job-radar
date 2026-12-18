import re
from datetime import datetime, timezone

from bs4 import BeautifulSoup

from apps.api.database import Job
from services.deduplication.deduplicator import compute_hash, dedup_key
from services.ingestion.base import JobRaw


def _clean_html(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    return re.sub(r"\s{2,}", " ", soup.get_text(separator=" ", strip=True))


def _normalize_company(name: str) -> str:
    return name.strip().title()


def normalize(raw: JobRaw) -> Job:
    company = _normalize_company(raw.company)
    title = raw.title.strip()
    url = raw.url.strip()

    description_raw = raw.description
    description_clean = _clean_html(raw.description) if raw.description else ""

    source_id = raw.source_id or re.sub(r"[^a-z0-9]", "-", url.lower())[:128]

    return Job(
        hash=compute_hash(company, title, url),
        source=raw.source,
        source_id=source_id,
        url=url,
        title=title,
        company=company,
        location=(raw.location or "").strip() or None,
        apply_email=raw.apply_email,
        dedup_key=dedup_key(company, title, raw.location),
        description_raw=description_raw,
        description_clean=description_clean,
        posted_at=raw.posted_at,
        ingested_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
        status="new",
    )
