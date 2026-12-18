import re
from functools import lru_cache

from services.normalization.skills import canonical, load_aliases, term_pattern

# ── Seniority ──────────────────────────────────────────────────────────────

_SENIORITY_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(staff)\b", re.I), "staff"),
    (re.compile(r"\b(principal)\b", re.I), "principal"),
    (re.compile(r"\b(lead|tech lead)\b", re.I), "lead"),
    (re.compile(r"\b(senior|sr\.?)\b", re.I), "senior"),
    (re.compile(r"\b(mid[\-\s]?level|intermediate)\b", re.I), "mid"),
    (re.compile(r"\b(junior|jr\.?)\b", re.I), "junior"),
    (re.compile(r"\b(intern|internship)\b", re.I), "intern"),
]


# Only for titles: in a description, "mentor our trainees" says nothing about the role.
_ENTRY_TITLE = re.compile(r"\b(practicante|trainee|pr[aá]cticas|internship|intern)\b", re.I)


def extract_entry_level(title: str) -> str | None:
    return "intern" if _ENTRY_TITLE.search(title) else None


def extract_seniority(text: str) -> str | None:
    for pattern, label in _SENIORITY_PATTERNS:
        if pattern.search(text):
            return label
    return None


# ── Remote type ────────────────────────────────────────────────────────────

_REMOTE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(fully[\s\-]remote|100%[\s\-]remote|remote[\s\-]first|remote[\s\-]only)\b", re.I), "remote"),
    (re.compile(r"\b(hybrid)\b", re.I), "hybrid"),
    (re.compile(r"\b(on[\s\-]?site|onsite|in[\s\-]office|office[\s\-]based|in[\s\-]person)\b", re.I), "onsite"),
    (re.compile(r"\b(remote)\b", re.I), "remote"),
]


def extract_remote_type(text: str) -> str | None:
    for pattern, label in _REMOTE_PATTERNS:
        if pattern.search(text):
            return label
    return None




# ── Tech stack ─────────────────────────────────────────────────────────────

# ponytail: fixed vocabulary, free and instant over thousands of jobs.
# Aliases (React / React.js) move to config/skill_aliases.yaml; LLM extraction
# only makes sense once a relevance filter narrows the job list.
_TECH_VOCAB: tuple[str, ...] = (
    "python", "java", "kotlin", "scala", "golang", "rust", "ruby", "php", "c#", "c++", ".net",
    "typescript", "javascript", "react", "react native", "next.js", "nextjs", "angular", "vue",
    "svelte", "astro", "node.js", "nodejs", "express", "nestjs", "tailwind", "html", "css",
    "fastapi", "django", "flask", "spring", "spring boot", "rails", "laravel", "flutter", "swift",
    "postgresql", "mysql", "sqlite", "mongodb", "redis", "elasticsearch", "oracle", "sql", "nosql",
    "dynamodb", "snowflake", "bigquery", "databricks", "spark", "airflow", "kafka", "rabbitmq",
    "docker", "kubernetes", "terraform", "ansible", "aws", "gcp", "azure", "linux", "bash",
    "nginx", "ci/cd", "github actions", "jenkins", "git", "github",
    "rest api", "graphql", "grpc", "websockets", "microservices", "asyncio",
    "celery", "sqlalchemy", "sqlmodel", "pydantic", "httpx", "pytest", "alembic", "structlog",
    "jinja2", "latex", "pdflatex", "ollama", "embeddings", "llm", "machine learning",
    "pytorch", "tensorflow", "pandas", "numpy", "power bi", "tableau", "excel",
    "selenium", "playwright", "cypress", "jest", "figma", "jira", "scrum",
)

@lru_cache
def _tech_patterns() -> list[tuple[str, re.Pattern]]:
    spellings = {t: canonical(t) for t in _TECH_VOCAB}
    for name, variants in load_aliases().items():
        spellings.update({v: name for v in (name, *variants)})
    return [(name, term_pattern(spelling)) for spelling, name in spellings.items()]


def extract_tech(text: str) -> list[str]:
    """Technologies explicitly mentioned in the text, as canonical lowercase names."""
    found: dict[str, None] = {}
    for name, pattern in _tech_patterns():
        if name not in found and pattern.search(text):
            found[name] = None
    return list(found)
