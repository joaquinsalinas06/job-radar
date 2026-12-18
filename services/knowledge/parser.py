from pathlib import Path
from typing import Optional

import frontmatter
import structlog
from sqlmodel import Session

from apps.api.database import KnowledgeEntry

logger = structlog.get_logger(__name__)

KNOWLEDGE_ROOT = Path(__file__).parent.parent.parent / "knowledge"

VALID_CHUNK_TYPES = {"experience", "projects", "skills", "education"}


def _infer_chunk_type(path: Path) -> str:
    for part in path.parts:
        if part in VALID_CHUNK_TYPES:
            return part
    return "general"


def _split_sections(content: str) -> list[str]:
    sections: list[str] = []
    current: list[str] = []

    for line in content.splitlines(keepends=True):
        if line.startswith("## ") and current:
            sections.append("".join(current).strip())
            current = [line]
        else:
            current.append(line)

    if current:
        sections.append("".join(current).strip())

    return [s for s in sections if s]


def parse_knowledge_base(root: Optional[Path] = None) -> list[KnowledgeEntry]:
    base = root or KNOWLEDGE_ROOT
    entries: list[KnowledgeEntry] = []

    for md_file in sorted(base.rglob("*.md")):
        if md_file.name == "memoria.md":  # learned preferences, not CV facts
            continue
        try:
            post = frontmatter.load(str(md_file))
        except Exception:
            logger.error("knowledge_parse_failed", file=str(md_file))
            continue

        chunk_type = _infer_chunk_type(md_file)
        metadata = dict(post.metadata)
        sections = _split_sections(post.content)

        if not sections:
            sections = [post.content.strip()]

        for idx, section in enumerate(sections):
            if not section:
                continue
            entry = KnowledgeEntry(
                source_file=md_file.relative_to(base).as_posix(),
                chunk_index=idx,
                chunk_type=chunk_type,
                content=section,
                entry_metadata=metadata,
                embedding_model=None,
                embedding=None,
            )
            entries.append(entry)

        logger.info(
            "knowledge_file_parsed",
            file=md_file.relative_to(base).as_posix(),
            chunks=len(sections),
            chunk_type=chunk_type,
        )

    return entries
