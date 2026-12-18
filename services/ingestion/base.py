from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from sqlmodel import Session, select

from apps.api.database import Job


@dataclass
class JobRaw:
    title: str
    company: str
    url: str
    description: str
    source: str
    source_id: Optional[str] = None
    posted_at: Optional[datetime] = None
    location: Optional[str] = None
    remote_type: Optional[str] = None  # only when the source states it
    seniority: Optional[str] = None
    apply_email: Optional[str] = None
    salary_min: Optional[float] = None  # only what the source states
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None  # month | year | hour
    listing_only: bool = False  # already stored: seen again in a list, no detail fetched


@dataclass
class IngestResult:
    source: str
    success: bool
    count: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


class BaseIngester(ABC):
    name: str
    base_url: str
    timeout: float = 90.0  # slow sources raise this

    @abstractmethod
    async def fetch(self) -> list[JobRaw]: ...

    async def ingest(self, session: Session, dry_run: bool = False) -> IngestResult:
        from services.deduplication.deduplicator import compute_hash, is_duplicate, is_repost, is_same_posting
        from services.extraction.regex_extractors import (
            extract_remote_type,
            extract_entry_level,
            extract_seniority,
            extract_tech,
        )
        from services.normalization.normalizer import normalize
        from services.offers.salary import apply_salary

        result = IngestResult(source=self.name, success=False)
        try:
            raws = await self.fetch()
        except Exception as exc:
            result.errors.append(str(exc))
            return result

        for raw in raws:
            try:
                job = normalize(raw)
                stated = (raw.salary_min, raw.salary_max, raw.salary_currency, raw.salary_period)
                stored = session.exec(select(Job).where(Job.url == job.url)).first() if raw.salary_min else None
                if stored and stored.salary_monthly is None and apply_salary(stored, *stated) and not dry_run:
                    session.add(stored)
                    session.commit()
                if (raw.listing_only or is_duplicate(job.hash, session) or is_repost(job, session)
                        or is_same_posting(raw.source, raw.source_id, session)):
                    result.skipped += 1
                    continue

                text = job.description_clean or ""
                # The title is the most reliable place for the level ("Senior ... mentoring juniors")
                job.seniority = extract_entry_level(job.title) or raw.seniority or extract_seniority(job.title) or extract_seniority(text)
                job.remote_type = raw.remote_type or extract_remote_type(f"{job.location or ''} {text}")
                apply_salary(job, *stated)
                job.stack = extract_tech(f"{job.title}\n{job.description_clean or ''}")
                job.ats_keywords = list(job.stack)

                if not dry_run:
                    session.add(job)
                    session.commit()
                result.count += 1
            except Exception as exc:
                session.rollback()
                result.errors.append(f"{raw.url}: {exc}")

        result.success = True
        return result
