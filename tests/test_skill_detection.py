import pytest

from apps.api.database import Job
from services.matching.skill import detect_skill_gaps, skill_score


def _make_job(stack: list[str], ats_keywords: list[str] | None = None, desc: str = "") -> Job:
    return Job(
        hash="h",
        source="test",
        url="https://example.com/1",
        title="Engineer",
        company="Co",
        stack=stack,
        ats_keywords=ats_keywords,
        description_clean=desc,
    )


# ── skill_score ────────────────────────────────────────────────────────────


def test_skill_score_full_overlap():
    job = _make_job(["Python", "FastAPI"])
    score = skill_score(job, {"python", "fastapi"})
    assert score == pytest.approx(1.0)


def test_skill_score_zero_overlap():
    job = _make_job(["Swift", "Kotlin"])
    score = skill_score(job, {"python", "fastapi"})
    assert score == pytest.approx(0.0)


def test_skill_score_partial():
    job = _make_job(["Python", "Go", "Rust"])
    score = skill_score(job, {"python"})
    assert score == pytest.approx(1 / 3)


def test_skill_score_case_insensitive():
    job = _make_job(["PYTHON", "FASTAPI"])
    score = skill_score(job, {"python", "fastapi"})
    assert score == pytest.approx(1.0)


def test_skill_score_empty_stack():
    job = _make_job([])
    assert skill_score(job, {"python"}) == pytest.approx(0.0)


def test_skill_score_no_stack():
    job = Job(hash="h", source="test", url="u", title="t", company="c")
    assert skill_score(job, {"python"}) == pytest.approx(0.0)


# ── detect_skill_gaps ──────────────────────────────────────────────────────


def test_gaps_all_missing():
    job = _make_job(["Go", "Kubernetes", "gRPC"])
    gaps = detect_skill_gaps(job, {"python", "fastapi"})
    assert set(gaps) == {"Go", "Kubernetes", "gRPC"}


def test_gaps_none_missing():
    job = _make_job(["Python", "FastAPI"])
    gaps = detect_skill_gaps(job, {"python", "fastapi"})
    assert gaps == []


def test_gaps_partial():
    job = _make_job(["Python", "Kubernetes", "gRPC"])
    gaps = detect_skill_gaps(job, {"python"})
    assert set(gaps) == {"Kubernetes", "gRPC"}
    # Python should not be in gaps
    assert "Python" not in gaps


def test_gaps_sorted_by_description_frequency():
    job = _make_job(
        ["Go", "Kubernetes"],
        desc="Kubernetes Kubernetes Kubernetes is required. Go is also needed.",
    )
    gaps = detect_skill_gaps(job, {"python"})
    assert gaps[0] == "Kubernetes"  # mentioned more often


def test_gaps_case_insensitive():
    job = _make_job(["PYTHON", "Go"])
    gaps = detect_skill_gaps(job, {"python"})
    assert "PYTHON" not in gaps
    assert "Go" in gaps
