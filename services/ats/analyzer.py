import re
from dataclasses import dataclass, field

from apps.api.database import Job
from services.normalization.skills import canonical, load_aliases, term_pattern
from services.ranking_config import load_ranking


@dataclass
class ATSResult:
    keyword_coverage: float | None
    missing_keywords: list[str] = field(default_factory=list)
    formatting_issues: list[str] = field(default_factory=list)
    ats_score: float | None = None


_ATS_UNFRIENDLY_PATTERNS = [
    (r"\\begin\{tabular\}", "Complex table (tabular environment)"),
    (r"\\begin\{minipage\}", "minipage column layout"),
    (r"\\multicolumn", "multicolumn layout"),
    (r"\\includegraphics", "Image/graphic (not parseable by ATS)"),
    (r"\\begin\{multicols\}", "multicols layout"),
    (r"\\columnbreak", "Column break"),
    (r"\\color\{", "Colored text (may cause parsing issues)"),
    (r"\\colorbox\{", "Colored boxes"),
]


def _plain_text(latex: str) -> str:
    """Rough plain-text extraction from LaTeX for keyword search."""
    text = re.sub(r"\\[a-zA-Z]+\*?\{([^}]*)\}", r" \1 ", latex)
    text = re.sub(r"\\[a-zA-Z]+\*?", " ", text)
    text = re.sub(r"[{}]", " ", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.lower()


_NICE_TO_HAVE = re.compile(r"nice[\s-]to[\s-]have|bonus|preferred qualifications|deseable|se valorar[aá]|plus", re.I)


def _mentions(keyword: str, text: str) -> bool:
    """True if any spelling of the keyword appears (React = React.js = ReactJS)."""
    name = canonical(keyword)
    spellings = {keyword.lower(), name, *load_aliases().get(name, [])}
    return any(term_pattern(s).search(text) for s in spellings)


def analyze_ats(job: Job, latex_content: str, pdf_text: str | None = None) -> ATSResult:
    """Keyword coverage over what an ATS actually reads (the PDF text when given)."""
    plain = pdf_text.lower() if pdf_text is not None else _plain_text(latex_content)
    issues = [d for pattern, d in _ATS_UNFRIENDLY_PATTERNS if re.search(pattern, latex_content)]
    keywords = [k.lower() for k in (job.ats_keywords or [])]

    if not keywords:  # nothing to measure: say so instead of claiming 100%
        return ATSResult(keyword_coverage=None, formatting_issues=issues, ats_score=None)

    description = job.description_clean or ""
    split = _NICE_TO_HAVE.search(description)
    required_part = description[: split.start()] if split else description
    nice_weight = load_ranking().nice_to_have_weight

    total = covered = 0.0
    missing: list[str] = []
    for keyword in keywords:
        optional = bool(split) and not _mentions(keyword, required_part) and _mentions(keyword, description)
        weight = nice_weight if optional else 1.0
        total += weight
        if _mentions(keyword, plain):
            covered += weight
        else:
            missing.append(keyword)
    coverage = covered / total if total else 0.0

    format_penalty = min(1.0, len(issues) * 0.1)
    return ATSResult(
        keyword_coverage=round(coverage, 4),
        missing_keywords=missing,
        formatting_issues=issues,
        ats_score=round(max(0.0, coverage * 0.8 + (1.0 - format_penalty) * 0.2), 4),
    )
