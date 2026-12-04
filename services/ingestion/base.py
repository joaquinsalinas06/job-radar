from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

from sqlmodel import Session


@dataclass
class JobRaw:
    title: str
    company: str
    url: str
    description: str
    source: str
    source_id: Optional[str] = None
    posted_at: Optional[datetime] = None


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

    @abstractmethod
    async def fetch(self) -> list[JobRaw]: ...

    async def ingest(self, session: Session, dry_run: bool = False) -> IngestResult:
        from services.deduplication.deduplicator import compute_hash, is_duplicate
        from services.extraction.regex_extractors import (
            extract_remote_type,
            extract_salary,
            extract_seniority,
        )
        from services.normalization.normalizer import normalize

        result = IngestResult(source=self.name, success=False)
        try:
            raws = await self.fetch()
        except Exception as exc:
            result.errors.append(str(exc))
            return result

        for raw in raws:
            try:
                job = normalize(raw)
                if is_duplicate(job.hash, session):
                    result.skipped += 1
                    continue

                job.seniority = extract_seniority(job.description_clean or "")
                job.remote_type = extract_remote_type(job.description_clean or "")
                job.salary_min, job.salary_max = extract_salary(job.description_clean or "")

                if not dry_run:
                    session.add(job)
                    session.commit()
                result.count += 1
            except Exception as exc:
                session.rollback()
                result.errors.append(f"{raw.url}: {exc}")

        result.success = True
        return result
