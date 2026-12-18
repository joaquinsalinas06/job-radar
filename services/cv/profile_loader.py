from dataclasses import dataclass
from pathlib import Path

import frontmatter
import structlog

from apps.api.config import get_settings

logger = structlog.get_logger(__name__)


@dataclass
class CVProfile:
    name: str
    email: str
    github: str
    linkedin: str | None
    location: str
    remote_pref: str
    phone: str = ""
    cv_language: str = "en"


def load_cv_profile() -> CVProfile:
    settings = get_settings()
    profile_path = Path(settings.knowledge_dir) / "profile.md"

    try:
        post = frontmatter.load(str(profile_path))
        meta = post.metadata
        return CVProfile(
            name=meta.get("name", ""),
            email=meta.get("email", ""),
            github=meta.get("github", ""),
            linkedin=meta.get("linkedin"),
            location=meta.get("location", ""),
            remote_pref=meta.get("remote_pref", "Remote"),
            phone=str(meta.get("phone") or ""),
            cv_language=str(meta.get("cv_language") or "en"),
        )
    except Exception as exc:
        logger.error("cv_profile_load_failed", path=str(profile_path), error=str(exc))
        raise
