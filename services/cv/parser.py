import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


@dataclass
class CVBullet:
    section: str
    content: str
    keywords: list[str] = field(default_factory=list)
    company: Optional[str] = None
    role: Optional[str] = None
    original_index: int = 0


@dataclass
class CVSection:
    name: str
    order: int
    latex_content: str
    bullets: list[CVBullet] = field(default_factory=list)


_TECH_VOCAB: set[str] = {
    "python", "fastapi", "postgresql", "redis", "docker", "aws", "celery",
    "typescript", "javascript", "react", "next.js", "nextjs", "tailwind",
    "sqlite", "sqlalchemy", "sqlmodel", "pydantic", "httpx", "pytest",
    "git", "github", "linux", "bash", "sql", "nosql", "rest", "api",
    "microservices", "kubernetes", "ci/cd", "github actions", "gcp", "azure",
    "asyncio", "async", "websockets", "graphql", "grpc", "kafka", "rabbitmq",
    "mongodb", "mysql", "elasticsearch", "nginx", "alembic", "structlog",
    "jinja2", "pdflatex", "latex", "ollama", "embeddings", "vector",
}


def _extract_item_keywords(text: str) -> list[str]:
    lower = text.lower()
    found = []
    # Multi-word first
    for tech in sorted(_TECH_VOCAB, key=len, reverse=True):
        if tech in lower and tech not in found:
            found.append(tech)
    return found


def _clean_latex(text: str) -> str:
    """Strip simple LaTeX commands, keep text content."""
    text = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", text)
    text = re.sub(r"\\[a-zA-Z]+", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def _extract_bullets(section_latex: str, section_name: str, company: Optional[str] = None, role: Optional[str] = None) -> list[CVBullet]:
    bullets = []
    # Match \item <content> (everything until next \item or end of itemize)
    item_pattern = re.compile(
        r"\\item\s+(.*?)(?=\\item|\\end\{itemize\}|$)",
        re.DOTALL,
    )
    for idx, m in enumerate(item_pattern.finditer(section_latex)):
        raw = m.group(1).strip()
        # Remove trailing whitespace/newlines
        content = _clean_latex(raw)
        if not content:
            continue
        keywords = _extract_item_keywords(content)
        bullets.append(CVBullet(
            section=section_name,
            content=content,
            keywords=keywords,
            company=company,
            role=role,
            original_index=idx,
        ))
    return bullets


def _detect_company_role(block: str) -> tuple[Optional[str], Optional[str]]:
    """Extract company name and role from a LaTeX experience block."""
    # Pattern: \textbf{Role} ... \textit{Company}
    role_match = re.search(r"\\textbf\{([^}]+)\}", block)
    company_match = re.search(r"\\textit\{([^}]+)\}", block)
    role = role_match.group(1) if role_match else None
    company = company_match.group(1) if company_match else None
    return company, role


def parse_cv(latex_path: str) -> list[CVSection]:
    """Parse a LaTeX CV file into CVSection objects with CVBullet lists.

    The file must use %% SECTION:name markers between sections.
    """
    text = Path(latex_path).read_text(encoding="utf-8")

    # Split on %% SECTION:name markers
    section_pattern = re.compile(r"%%\s*SECTION:(\w+)", re.MULTILINE)
    markers = list(section_pattern.finditer(text))

    if not markers:
        return []

    sections: list[CVSection] = []
    for order, marker in enumerate(markers):
        name = marker.group(1).lower()
        start = marker.end()
        end = markers[order + 1].start() if order + 1 < len(markers) else len(text)
        content = text[start:end].strip()

        bullets: list[CVBullet] = []

        if name == "experience":
            # Split into per-company blocks at \textbf (role line)
            company, role = _detect_company_role(content)
            bullets = _extract_bullets(content, name, company=company, role=role)

        elif name in ("projects", "education"):
            company, role = _detect_company_role(content)
            bullets = _extract_bullets(content, name, company=company, role=role)

        elif name == "skills":
            # Skills section: parse label: items lines
            bullets = []  # skills handled separately in renderer

        sections.append(CVSection(
            name=name,
            order=order,
            latex_content=content,
            bullets=bullets,
        ))

    return sections


def get_all_bullets(sections: list[CVSection]) -> list[CVBullet]:
    bullets = []
    for sec in sections:
        bullets.extend(sec.bullets)
    return bullets
