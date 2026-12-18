import pytest

from apps.api.database import Job
from services.matching.profile import UserProfile
from services.matching.keyword import keyword_score
from services.matching.scorer import score_job, _seniority_score, _preferences_score
from services.ranking_config import load_ranking

WEIGHTS = load_ranking().weights


def _profile(**kwargs) -> UserProfile:
    defaults = dict(
        skills={"python", "fastapi", "postgresql"},
        keywords={"python", "backend", "api", "rest", "fastapi"},
        target_seniority="mid",
        target_remote="remote",
        target_salary_min=80_000,
        embedding=None,
    )
    defaults.update(kwargs)
    return UserProfile(**defaults)


def _job(**kwargs) -> Job:
    defaults = dict(
        hash="h",
        source="test",
        url="https://example.com/1",
        title="Backend Engineer",
        company="Acme",
        seniority="mid",
        remote_type="remote",
        salary_monthly=5_000,
        stack=["Python", "FastAPI", "PostgreSQL"],
        ats_keywords=["python", "fastapi", "backend"],
    )
    defaults.update(kwargs)
    j = Job(**defaults)
    j.id = 1
    return j


# ── keyword_score ──────────────────────────────────────────────────────────


def test_keyword_score_full_overlap():
    job = _job(ats_keywords=["python", "backend", "api"])
    profile = _profile(keywords={"python", "backend", "api"})
    assert keyword_score(job, profile.keywords) == pytest.approx(1.0)


def test_keyword_score_no_overlap():
    job = _job(ats_keywords=["swift", "ios"])
    profile = _profile(keywords={"python", "backend"})
    assert keyword_score(job, profile.keywords) == pytest.approx(0.0)


def test_keyword_score_no_keywords():
    job = _job(ats_keywords=None)
    profile = _profile()
    assert keyword_score(job, profile.keywords) == pytest.approx(0.0)


# ── _seniority_score ───────────────────────────────────────────────────────


def test_seniority_exact_match():
    job = _job(seniority="mid")
    assert _seniority_score(job, "mid") == pytest.approx(1.0)


def test_seniority_one_level_off():
    job = _job(seniority="senior")
    assert _seniority_score(job, "mid") == pytest.approx(0.7)


def test_seniority_two_levels_off():
    job = _job(seniority="staff")  # staff=4, mid=2, diff=2
    assert _seniority_score(job, "mid") == pytest.approx(0.4)


def test_seniority_three_levels_off():
    job = _job(seniority="intern")
    assert _seniority_score(job, "senior") == pytest.approx(0.0)


def test_seniority_unknown():
    job = _job(seniority=None)
    assert _seniority_score(job, "mid") == pytest.approx(0.5)


# ── _preferences_score ─────────────────────────────────────────────────────


def test_preferences_remote_match():
    job = _job(remote_type="remote", salary_monthly=9_000)
    profile = _profile(target_remote="remote", target_salary_min=4_000)
    score = _preferences_score(job, profile)
    assert score == pytest.approx(1.0)


def test_preferences_remote_mismatch():
    job = _job(remote_type="onsite", salary_min=None)
    profile = _profile(target_remote="remote")
    score = _preferences_score(job, profile)
    assert score < 0.5


def test_preferences_hybrid_partial():
    job = _job(remote_type="hybrid", salary_monthly=5_000)
    profile = _profile(target_remote="remote", target_salary_min=4_000)
    score = _preferences_score(job, profile)
    assert 0.0 < score < 1.0


# ── score_job end-to-end ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_job_returns_matchresult(session, conn):
    job = _job()
    session.add(job)
    session.commit()
    session.refresh(job)

    profile = _profile()
    result = await score_job(job, profile, conn)

    assert result.job_id == job.id
    assert 0.0 <= result.match_score <= 1.0
    assert isinstance(result.skill_gaps, list)


@pytest.mark.asyncio
async def test_score_job_no_stack_no_keywords(session, conn):
    job = Job(
        hash="empty-job",
        source="test",
        url="https://example.com/empty",
        title="Unknown Role",
        company="Mystery Co",
        stack=None,
        ats_keywords=None,
        seniority=None,
        remote_type=None,
        salary_min=None,
    )
    job.id = 2
    session.add(job)
    session.commit()
    session.refresh(job)

    profile = _profile()
    result = await score_job(job, profile, conn)
    assert 0.0 <= result.match_score <= 1.0
    assert result.skill_gaps == []
