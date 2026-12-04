import re
from dataclasses import dataclass, field

from apps.api.database import Job


@dataclass
class ATSResult:
    keyword_coverage: float
    missing_keywords: list[str] = field(default_factory=list)
    formatting_issues: list[str] = field(default_factory=list)
    ats_score: float = 0.0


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


def analyze_ats(job: Job, latex_content: str) -> ATSResult:
    """Compute ATS keyword coverage and detect formatting issues."""
    plain = _plain_text(latex_content)

    # Keyword coverage
    job_keywords: list[str] = []
    if job.ats_keywords:
        job_keywords = [k.lower() for k in job.ats_keywords]

    if not job_keywords:
        keyword_coverage = 1.0  # no keywords to check → full coverage by default
        missing: list[str] = []
    else:
        present = [kw for kw in job_keywords if kw in plain]
        missing = [kw for kw in job_keywords if kw not in plain]
        keyword_coverage = len(present) / len(job_keywords)

    # Formatting issues
    issues: list[str] = []
    for pattern, description in _ATS_UNFRIENDLY_PATTERNS:
        if re.search(pattern, latex_content):
            issues.append(description)

    # ATS score: keyword coverage (80%) + formatting (20% penalty per issue)
    format_penalty = min(1.0, len(issues) * 0.1)
    ats_score = round(max(0.0, keyword_coverage * 0.8 + (1.0 - format_penalty) * 0.2), 4)

    return ATSResult(
        keyword_coverage=round(keyword_coverage, 4),
        missing_keywords=missing,
        formatting_issues=issues,
        ats_score=ats_score,
    )
