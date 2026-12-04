import hashlib

import structlog
from sqlmodel import Session, select

from apps.api.database import Job

logger = structlog.get_logger(__name__)


def compute_hash(company: str, title: str, url: str) -> str:
    key = f"{company.lower()}:{title.lower()}:{url}"
    return hashlib.sha256(key.encode()).hexdigest()


def is_duplicate(hash_val: str, session: Session) -> bool:
    existing = session.exec(select(Job).where(Job.hash == hash_val)).first()
    if existing:
        logger.info("job.duplicate", hash=hash_val[:8], title=existing.title)
        return True
    return False
