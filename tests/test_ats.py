import pytest

from apps.api.database import Job
from services.ats.analyzer import analyze_ats, ATSResult


def _job(ats_keywords: list[str] | None = None) -> Job:
    return Job(
        hash="h",
        source="test",
        url="https://example.com/1",
        title="Backend Engineer",
        company="Acme",
        ats_keywords=ats_keywords,
    )


_SAMPLE_LATEX = r"""
\begin{document}
\item Python developer with FastAPI experience.
\item Built REST APIs and managed PostgreSQL databases.
\item Docker containerization and CI/CD with GitHub Actions.
\end{document}
"""


def test_ats_result_type():
    result = analyze_ats(_job(["python", "fastapi"]), _SAMPLE_LATEX)
    assert isinstance(result, ATSResult)


def test_keyword_coverage_full():
    job = _job(["python", "fastapi"])
    result = analyze_ats(job, _SAMPLE_LATEX)
    assert result.keyword_coverage == pytest.approx(1.0)
    assert result.missing_keywords == []


def test_keyword_coverage_partial():
    job = _job(["python", "fastapi", "kubernetes"])
    result = analyze_ats(job, _SAMPLE_LATEX)
    assert result.keyword_coverage == pytest.approx(2 / 3, abs=1e-3)
    assert "kubernetes" in result.missing_keywords


def test_keyword_coverage_zero():
    job = _job(["swift", "kotlin", "ios"])
    result = analyze_ats(job, _SAMPLE_LATEX)
    assert result.keyword_coverage == pytest.approx(0.0)
    assert set(result.missing_keywords) == {"swift", "kotlin", "ios"}


def test_no_keywords_means_no_data():
    result = analyze_ats(_job(ats_keywords=None), _SAMPLE_LATEX)
    assert result.keyword_coverage is None and result.ats_score is None


def test_aliases_count_as_present():
    result = analyze_ats(_job(["react"]), "", pdf_text="Built UIs with React.js")
    assert result.keyword_coverage == pytest.approx(1.0)


def test_ats_score_between_0_and_1():
    job = _job(["python", "fastapi", "kubernetes"])
    result = analyze_ats(job, _SAMPLE_LATEX)
    assert 0.0 <= result.ats_score <= 1.0


def test_formatting_issue_detected():
    latex_with_table = r"""
\begin{document}
\begin{tabular}{cc}
A & B \\
\end{tabular}
\end{document}
"""
    job = _job(["python"])
    result = analyze_ats(job, latex_with_table)
    assert len(result.formatting_issues) >= 1
    assert any("tabular" in issue.lower() for issue in result.formatting_issues)


def test_clean_latex_no_formatting_issues():
    job = _job(["python"])
    result = analyze_ats(job, _SAMPLE_LATEX)
    assert result.formatting_issues == []


def test_ats_score_penalized_by_formatting():
    latex_bad = _SAMPLE_LATEX + r"""
\begin{tabular}{cc}A & B\\\end{tabular}
\begin{minipage}{0.5\textwidth}col\end{minipage}
"""
    latex_good = _SAMPLE_LATEX
    job = _job(["python"])
    score_bad = analyze_ats(job, latex_bad).ats_score
    score_good = analyze_ats(job, latex_good).ats_score
    assert score_bad < score_good
