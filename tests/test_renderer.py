"""Renderer tests — verify template output without compiling PDF (no pdflatex in CI)."""
from pathlib import Path

import pytest
from jinja2 import Environment, FileSystemLoader

from apps.api.database import Job
from services.cv.parser import parse_cv, get_all_bullets
from services.cv.renderer import _build_context, _make_jinja_env, latex_escape
from services.cv.selector import select_bullets
from services.matching.profile import UserProfile

_KNOWLEDGE = str(Path(__file__).parent / "fixtures" / "knowledge")
_TEMPLATES_DIR = Path(__file__).parent.parent / "templates" / "latex"


def _profile() -> UserProfile:
    return UserProfile(
        skills={"python", "fastapi", "redis"},
        keywords={"python", "backend", "redis"},
        target_seniority="mid",
        target_remote="remote",
        target_salary_min=80_000,
        embedding=None,
    )


def _job() -> Job:
    j = Job(
        hash="h",
        source="test",
        url="https://example.com/1",
        title="Backend Engineer",
        company="Acme Corp",
        stack=["Python", "FastAPI"],
        ats_keywords=["python", "fastapi", "backend"],
    )
    j.id = 1
    return j


def test_jinja_env_uses_custom_delimiters():
    env = _make_jinja_env(_TEMPLATES_DIR)
    # Custom delimiters — should render (((var))) not {{var}}
    tmpl = env.from_string("Hello (((name)))!")
    assert tmpl.render(name="World") == "Hello World!"


def test_jinja_env_no_autoescape():
    env = _make_jinja_env(_TEMPLATES_DIR)
    # LaTeX special chars must NOT be escaped
    tmpl = env.from_string("(((content)))")
    assert tmpl.render(content=r"\textbf{Test} & 100\%") == r"\textbf{Test} & 100\%"


def test_build_context_keys():
    sections = parse_cv(_KNOWLEDGE)
    bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    selected = select_bullets(job, bullets, profile)
    ctx = _build_context(job, selected, _KNOWLEDGE)
    assert "name" in ctx
    assert "experience_jobs" in ctx
    assert "skill_groups" in ctx
    assert "education" in ctx
    assert "job_title" in ctx


def test_render_main_template_produces_latex():
    sections = parse_cv(_KNOWLEDGE)
    bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    selected = select_bullets(job, bullets, profile)

    env = _make_jinja_env(_TEMPLATES_DIR)
    template = env.get_template("main.j2")
    ctx = _build_context(job, selected, _KNOWLEDGE)
    output = template.render(**ctx)

    assert r"\documentclass" in output
    assert r"\begin{document}" in output
    assert r"\end{document}" in output
    assert r"\section{Experience}" in output


def test_render_contains_selected_bullets():
    sections = parse_cv(_KNOWLEDGE)
    all_bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    selected = select_bullets(job, all_bullets, profile)

    env = _make_jinja_env(_TEMPLATES_DIR)
    template = env.get_template("main.j2")
    ctx = _build_context(job, selected, _KNOWLEDGE)
    output = template.render(**ctx)

    exp_bullets = selected.get("experience", [])
    for bullet in exp_bullets:
        assert latex_escape(bullet.content) in output


def test_render_no_jinja_artifacts():
    """Ensure no unrendered Jinja tags leak into the output."""
    sections = parse_cv(_KNOWLEDGE)
    all_bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    selected = select_bullets(job, all_bullets, profile)

    env = _make_jinja_env(_TEMPLATES_DIR)
    template = env.get_template("main.j2")
    ctx = _build_context(job, selected, _KNOWLEDGE)
    output = template.render(**ctx)

    assert "(((" not in output
    assert ")))" not in output
    assert "((*" not in output
    assert "*))" not in output


def test_render_all_bullets_produces_complete_cv():
    """With all bullets selected, output contains all section headers."""
    sections = parse_cv(_KNOWLEDGE)
    all_bullets = get_all_bullets(sections)
    job = _job()
    profile = _profile()
    selected = select_bullets(job, all_bullets, profile, max_bullets_per_section=100)

    env = _make_jinja_env(_TEMPLATES_DIR)
    template = env.get_template("main.j2")
    ctx = _build_context(job, selected, _KNOWLEDGE)
    output = template.render(**ctx)

    assert r"\section{Experience}" in output
    assert r"\section{Skills}" in output
    assert r"\section{Education}" in output


def test_context_comes_only_from_knowledge():
    ctx = _build_context(_job(), {}, _KNOWLEDGE)
    assert [j["company"] for j in ctx["experience_jobs"]] == ["Acme Corp"]
    assert ctx["education"][0]["institution"] == "Test University"
    assert [g["label"] for g in ctx["skill_groups"]] == ["Languages", "Databases"]


def test_latex_escape():
    assert latex_escape("40% of C# & a_b") == r"40\% of C\# \& a\_b"
