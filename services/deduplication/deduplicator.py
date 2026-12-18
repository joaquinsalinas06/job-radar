import hashlib
import re

import structlog
from sqlmodel import Session, select

from apps.api.database import Job

logger = structlog.get_logger(__name__)


def compute_hash(company: str, title: str, url: str) -> str:
    key = f"{company.lower()}:{title.lower()}:{url}"
    return hashlib.sha256(key.encode()).hexdigest()


def dedup_key(company: str, title: str, location: str | None) -> str:
    """Same posting seen on two boards: compare letters and digits only."""
    city = (location or "").split(",")[0]
    return "|".join(re.sub(r"[^a-z0-9]", "", part.lower()) for part in (company, title, city))


def is_repost(job: Job, session: Session) -> bool:
    if not job.dedup_key:
        return False
    other = session.exec(
        select(Job).where(Job.dedup_key == job.dedup_key, Job.source != job.source)
    ).first()
    return other is not None


def is_same_posting(source: str, source_id: str | None, session: Session) -> bool:
    """The board's own id survives a title edit, which changes the hash and the URL slug."""
    if not source_id:
        return False
    return session.exec(select(Job.id).where(Job.source == source, Job.source_id == source_id)).first() is not None


def is_duplicate(hash_val: str, session: Session) -> bool:
    existing = session.exec(select(Job).where(Job.hash == hash_val)).first()
    if existing:
        logger.info("job.duplicate", hash=hash_val[:8], title=existing.title)
        return True
    return False
