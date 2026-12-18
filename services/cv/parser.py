"""Build CV content from the knowledge base — the only source of truth for CVs."""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import frontmatter
import structlog

from services.extraction.regex_extractors import extract_tech

logger = structlog.get_logger(__name__)

_CV_SECTIONS = ("experience", "projects", "skills", "education")


@dataclass
class CVBullet:
    section: str
    content: str
    keywords: list[str] = field(default_factory=list)
    company: Optional[str] = None
    role: Optional[str] = None
    original_index: int = 0
    source: Optional[str] = None  # knowledge file the bullet came from


@dataclass
class CVEntry:
    source: str
    metadata: dict
    groups: dict[str, list[str]]  # "## heading" -> bullet list


@dataclass
class CVSection:
    name: str
    order: int
    entries: list[CVEntry] = field(default_factory=list)
    bullets: list[CVBullet] = field(default_factory=list)


def _read_groups(content: str) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = {}
    heading = ""
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip()
        elif stripped.startswith(("- ", "* ", "+ ")):
            groups.setdefault(heading, []).append(stripped[2:].strip())
    return groups


def parse_cv(knowledge_dir: str) -> list[CVSection]:
    """Read knowledge/{experience,projects,skills,education}/*.md into CV sections."""
    base = Path(knowledge_dir)
    if not base.is_dir():
        raise FileNotFoundError(f"Knowledge directory not found: {base}")

    sections: list[CVSection] = []
    for order, name in enumerate(_CV_SECTIONS):
        section = CVSection(name=name, order=order)
        for md_file in sorted((base / name).glob("*.md")):
            post = frontmatter.load(str(md_file))
            entry = CVEntry(
                source=md_file.relative_to(base).as_posix(),
                metadata=dict(post.metadata),
                groups=_read_groups(post.content),
            )
            section.entries.append(entry)
            if name == "skills":
                continue  # skills render as "label: items", not as bullets
            for text in (t for items in entry.groups.values() for t in items):
                section.bullets.append(CVBullet(
                    section=name,
                    content=text,
                    keywords=extract_tech(text),
                    company=entry.metadata.get("company") or entry.metadata.get("name"),
                    role=entry.metadata.get("role"),
                    original_index=len(section.bullets),
                    source=entry.source,
                ))
        if section.entries:
            sections.append(section)

    logger.info("cv.knowledge_parsed", sections=[s.name for s in sections])
    return sections


def get_all_bullets(sections: list[CVSection]) -> list[CVBullet]:
    return [b for s in sections for b in s.bullets]
