import math
import pytest

from services.matching.semantic import cosine_similarity
from services.ranking_config import load_ranking

WEIGHTS = load_ranking().weights


# ── cosine_similarity ──────────────────────────────────────────────────────


def test_cosine_identical_vectors():
    v = [1.0, 0.0, 0.0]
    assert cosine_similarity(v, v) == pytest.approx(1.0)


def test_cosine_orthogonal_vectors():
    a = [1.0, 0.0, 0.0]
    b = [0.0, 1.0, 0.0]
    assert cosine_similarity(a, b) == pytest.approx(0.0)


def test_cosine_opposite_vectors():
    a = [1.0, 0.0]
    b = [-1.0, 0.0]
    result = cosine_similarity(a, b)
    # Clamped to 0.0 since we return max(0, min(1, cos))
    assert result == pytest.approx(0.0)


def test_cosine_partial_overlap():
    a = [1.0, 1.0, 0.0]
    b = [1.0, 0.0, 1.0]
    # cos = 1 / (sqrt(2) * sqrt(2)) = 0.5
    assert cosine_similarity(a, b) == pytest.approx(0.5, abs=1e-6)


def test_cosine_dimension_mismatch():
    with pytest.raises(ValueError, match="dimension mismatch"):
        cosine_similarity([1.0, 0.0], [1.0, 0.0, 0.0])


def test_cosine_zero_vector():
    a = [0.0, 0.0, 0.0]
    b = [1.0, 0.0, 0.0]
    assert cosine_similarity(a, b) == pytest.approx(0.0)


# ── WEIGHTS ────────────────────────────────────────────────────────────────


def test_weights_sum_to_one():
    total = sum(WEIGHTS.values())
    assert total == pytest.approx(1.0, abs=1e-9)


def test_weights_all_positive():
    for key, val in WEIGHTS.items():
        assert val > 0, f"Weight '{key}' must be positive"


def test_weights_keys():
    assert set(WEIGHTS.keys()) == {"semantic", "keyword", "skill", "location", "seniority", "preferences"}


# ── score bounds ───────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_job_bounds(session, conn):
    from apps.api.database import Job
    from services.matching.profile import UserProfile
    from services.matching.scorer import score_job

    job = Job(
        hash="testhash",
        source="test",
        url="https://example.com/1",
        title="Backend Engineer",
        company="Acme",
        seniority="mid",
        remote_type="remote",
        salary_min=100_000,
        stack=["Python", "FastAPI"],
        ats_keywords=["python", "backend", "api"],
    )
    session.add(job)
    session.commit()
    session.refresh(job)

    profile = UserProfile(
        skills={"python", "fastapi", "postgresql"},
        keywords={"python", "backend", "api", "rest"},
        target_seniority="mid",
        target_remote="remote",
        target_salary_min=80_000,
        embedding=None,  # no Ollama in tests
    )

    result = await score_job(job, profile, conn)
    assert 0.0 <= result.match_score <= 1.0
    assert 0.0 <= result.keyword <= 1.0
    assert 0.0 <= result.skill <= 1.0
    assert 0.0 <= result.seniority <= 1.0
    assert 0.0 <= result.preferences <= 1.0


@pytest.mark.asyncio
async def test_score_job_higher_for_matching_profile(session, conn):
    from apps.api.database import Job
    from services.matching.profile import UserProfile
    from services.matching.scorer import score_job

    job_match = Job(
        hash="hash-match",
        source="test",
        url="https://example.com/match",
        title="Python Backend Engineer",
        company="Acme",
        seniority="mid",
        remote_type="remote",
        salary_min=90_000,
        stack=["Python", "FastAPI", "PostgreSQL"],
        ats_keywords=["python", "fastapi", "postgresql", "rest"],
    )
    job_nomatch = Job(
        hash="hash-nomatch",
        source="test",
        url="https://example.com/nomatch",
        title="iOS Developer",
        company="Mobile Co",
        seniority="junior",
        remote_type="onsite",
        salary_min=40_000,
        stack=["Swift", "Objective-C", "Xcode"],
        ats_keywords=["swift", "ios", "mobile"],
    )
    session.add(job_match)
    session.add(job_nomatch)
    session.commit()
    session.refresh(job_match)
    session.refresh(job_nomatch)

    profile = UserProfile(
        skills={"python", "fastapi", "postgresql"},
        keywords={"python", "fastapi", "backend", "rest"},
        target_seniority="mid",
        target_remote="remote",
        target_salary_min=80_000,
        embedding=None,
    )

    r_match = await score_job(job_match, profile, conn)
    r_nomatch = await score_job(job_nomatch, profile, conn)
    assert r_match.match_score > r_nomatch.match_score
