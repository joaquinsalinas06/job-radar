from pathlib import Path
import pytest

from services.cv.parser import CVBullet, CVSection, get_all_bullets, parse_cv

_BASE_TEX = str(Path(__file__).parent.parent / "templates" / "latex" / "base.tex")


def test_parse_cv_returns_sections():
    sections = parse_cv(_BASE_TEX)
    assert len(sections) >= 4
    names = {s.name for s in sections}
    assert "experience" in names
    assert "education" in names
    assert "skills" in names


def test_sections_have_correct_order():
    sections = parse_cv(_BASE_TEX)
    orders = [s.order for s in sections]
    assert orders == sorted(orders)


def test_experience_has_bullets():
    sections = parse_cv(_BASE_TEX)
    exp = next(s for s in sections if s.name == "experience")
    assert len(exp.bullets) >= 3


def test_bullets_have_content():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    for b in all_bullets:
        assert isinstance(b, CVBullet)
        assert b.content.strip()


def test_bullets_have_section_set():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    for b in all_bullets:
        assert b.section in {"experience", "projects", "education", "skills"}


def test_experience_bullets_detect_keywords():
    sections = parse_cv(_BASE_TEX)
    exp = next(s for s in sections if s.name == "experience")
    # Redis caching bullet should detect "redis"
    redis_bullets = [b for b in exp.bullets if "redis" in b.keywords]
    assert len(redis_bullets) >= 1


def test_bullets_company_linked():
    sections = parse_cv(_BASE_TEX)
    exp = next(s for s in sections if s.name == "experience")
    companies = {b.company for b in exp.bullets if b.company}
    assert len(companies) >= 1


def test_get_all_bullets_flattens():
    sections = parse_cv(_BASE_TEX)
    all_bullets = get_all_bullets(sections)
    total = sum(len(s.bullets) for s in sections)
    assert len(all_bullets) == total


def test_parse_missing_file():
    with pytest.raises(Exception):
        parse_cv("/nonexistent/path/base.tex")
