from pathlib import Path

import pytest

from apps.api.database import Job
from services.cv.parser import CVBullet, parse_cv, get_all_bullets
from services.cv.selector import select_bullets
from services.matching.profile import UserProfile

_BASE_TEX = str(Path(__file__).parent.parent / "templates" / "latex" / "base.tex")


def _profile(**kwargs) -> UserProfile:
    defaults = dict(
        skills={"python", "fastapi", "redis", "celery"},
        keywords={"python", "backend", "redis", "async", "api"},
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
        stack=["Python", "FastAPI", "Redis"],
        ats_keywords=["python", "redis", "async", "backend"],
    )
    defaults.update(kwargs)
    return Job(**defaults)


def test_select_returns_dict_of_lists():
    sections = parse_cv(_BASE_TEX)
    bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    result = select_bullets(job, bullets, profile)
    assert isinstance(result, dict)
    for v in result.values():
        assert isinstance(v, list)
        assert all(isinstance(b, CVBullet) for b in v)


def test_select_respects_max_bullets():
    sections = parse_cv(_BASE_TEX)
    bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    result = select_bullets(job, bullets, profile, max_bullets_per_section=2)
    for section_name, selected in result.items():
        if section_name != "education":  # education is never filtered
            assert len(selected) <= 2


def test_education_never_filtered():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    edu_count = sum(1 for b in all_bullets if b.section == "education")
    job = _job()
    profile = _profile()
    result = select_bullets(job, all_bullets, profile, max_bullets_per_section=1)
    edu_selected = len(result.get("education", []))
    assert edu_selected == edu_count


def test_selected_is_subset_of_original():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    original_contents = {b.content for b in all_bullets}
    job = _job()
    profile = _profile()
    result = select_bullets(job, all_bullets, profile)
    for bullets in result.values():
        for b in bullets:
            assert b.content in original_contents


def test_bullet_text_never_modified():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    original_map = {b.content: b.content for b in all_bullets}
    job = _job()
    profile = _profile()
    result = select_bullets(job, all_bullets, profile)
    for bullets in result.values():
        for b in bullets:
            assert b.content == original_map[b.content]


def test_original_order_preserved_within_section():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    result = select_bullets(job, all_bullets, profile)
    for bullets in result.values():
        indices = [b.original_index for b in bullets]
        assert indices == sorted(indices)


def test_relevant_bullets_ranked_higher():
    """A Python/Redis job should select Python/Redis bullets over unrelated ones."""
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    job = _job(ats_keywords=["redis", "celery", "async"])
    profile = _profile()
    result = select_bullets(job, all_bullets, profile, max_bullets_per_section=2)
    exp_bullets = result.get("experience", [])
    exp_contents = " ".join(b.content.lower() for b in exp_bullets)
    # The redis/celery bullet should be in top 2
    assert "redis" in exp_contents or "celery" in exp_contents
