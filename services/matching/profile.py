import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import frontmatter
import structlog

from apps.api.config import get_settings
from services.extraction.regex_extractors import extract_tech

logger = structlog.get_logger(__name__)


@dataclass
class UserProfile:
    skills: set[str] = field(default_factory=set)
    keywords: set[str] = field(default_factory=set)
    target_seniority: str = "mid"
    target_remote: str = "remote"
    target_salary_min: int = 0
    embedding: Optional[list[float]] = None


def _extract_list_items(text: str) -> list[str]:
    """Extract bullet-list items from markdown text."""
    items = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith(("-", "*", "+")):
            item = re.sub(r"^[-*+]\s+", "", line).strip()
            # Take only the part before " (" for items like "FastAPI (async)"
            item = re.split(r"\s+\(", item)[0].strip()
            if item:
                items.append(item.lower())
    return items


def load_profile(knowledge_dir: Optional[str] = None) -> UserProfile:
    settings = get_settings()
    base = Path(knowledge_dir or settings.knowledge_dir)

    # Preferences live in profile.md (what the UI edits); env values are only defaults.
    prefs: dict = {}
    profile_md = base / "profile.md"
    if profile_md.exists():
        try:
            prefs = frontmatter.load(str(profile_md)).metadata
        except Exception as exc:
            logger.error("profile.preferences_parse_error", file=str(profile_md), error=str(exc))

    def pref(key: str):
        value = prefs.get(key)
        return getattr(settings, key) if value is None else value

    profile = UserProfile(
        target_seniority=pref("target_seniority"),
        target_remote=pref("target_remote"),
        target_salary_min=int(pref("target_salary_min")),
    )

    # Parse skills from knowledge/skills/**/*.md
    skills_dir = base / "skills"
    if skills_dir.exists():
        for md_file in skills_dir.rglob("*.md"):
            try:
                text = md_file.read_text(encoding="utf-8")
                items = _extract_list_items(text)
                profile.skills.update(items)
                profile.skills.update(extract_tech(text))
            except Exception as exc:
                logger.warning("profile.skills_parse_error", file=str(md_file), error=str(exc))

    # What you actually built with counts too, even if skills/ does not list it.
    for folder in ("experience", "projects"):
        for md_file in (base / folder).rglob("*.md"):
            try:
                profile.skills.update(extract_tech(md_file.read_text(encoding="utf-8")))
            except Exception as exc:
                logger.warning("profile.skills_parse_error", file=str(md_file), error=str(exc))

    # Parse keywords from experience + profile
    for md_file in base.rglob("*.md"):
        if md_file.name == "memoria.md":
            continue
        try:
            text = md_file.read_text(encoding="utf-8")
            # Extract YAML frontmatter keywords field
            post = frontmatter.loads(text)
            kws = post.metadata.get("keywords", [])
            if isinstance(kws, list):
                profile.keywords.update(k.lower() for k in kws)
            # Also extract bullet items from all sections as generic keywords
            items = _extract_list_items(text)
            profile.keywords.update(items)
        except Exception as exc:
            logger.warning("profile.keywords_parse_error", file=str(md_file), error=str(exc))

    # Skills are a subset of keywords — ensure consistency
    profile.keywords.update(profile.skills)

    logger.info(
        "profile.loaded",
        skills=len(profile.skills),
        keywords=len(profile.keywords),
        target_seniority=profile.target_seniority,
        target_remote=profile.target_remote,
    )
    return profile
