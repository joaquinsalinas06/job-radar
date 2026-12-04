import asyncio
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog
from jinja2 import Environment, FileSystemLoader

from apps.api.config import get_settings
from apps.api.database import CVGeneration, Job
from services.cv.parser import CVBullet
from services.cv.profile_loader import load_cv_profile

logger = structlog.get_logger(__name__)

_PDFLATEX_TIMEOUT = 30


class CVCompilationError(Exception):
    pass


def _make_jinja_env(templates_dir: Path) -> Environment:
    return Environment(
        loader=FileSystemLoader(str(templates_dir)),
        block_start_string="((*",
        block_end_string="*))",
        variable_start_string="(((",
        variable_end_string=")))",
        comment_start_string="((#",
        comment_end_string="#))",
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        autoescape=False,
    )


def _build_context(job: Job, selected_bullets: dict[str, list[CVBullet]]) -> dict:
    """Build the Jinja2 template context from job + selected bullets."""
    profile = load_cv_profile()

    exp_bullets = selected_bullets.get("experience", [])
    proj_bullets = selected_bullets.get("projects", [])
    edu_bullets = selected_bullets.get("education", [])

    companies_seen: list[str] = []
    bullets_by_company: dict[str, list[CVBullet]] = {}
    for b in exp_bullets:
        key = b.company or "Unknown"
        if key not in companies_seen:
            companies_seen.append(key)
            bullets_by_company[key] = []
        bullets_by_company[key].append(b)

    experience_jobs = []
    for company in companies_seen:
        bullets = bullets_by_company[company]
        first = bullets[0]
        experience_jobs.append({
            "company": first.company or "Unknown",
            "role": first.role or "Software Engineer",
            "start_date": "2022-03",
            "end_date": "2024-01",
            "location": profile.remote_pref,
            "bullets": bullets,
        })

    if not experience_jobs:
        experience_jobs = [{
            "company": "Company",
            "role": "Software Engineer",
            "start_date": "2022-03",
            "end_date": "Present",
            "location": profile.remote_pref,
            "bullets": [],
        }]

    projects = [{
        "name": "Job Intelligence Platform",
        "url": f"https://github.com/{profile.github}/job-intelligence",
        "url_display": f"github.com/{profile.github}/job-intelligence",
        "bullets": proj_bullets,
    }] if proj_bullets else []

    education = [{
        "degree": "Bachelor of Science in Computer Science",
        "institution": "Universidad",
        "start_date": "2019-08",
        "end_date": "2023-12",
        "location": profile.location,
        "gpa": None,
        "note": None,
        "bullets": edu_bullets,
    }]

    skill_groups = [
        {"label": "Languages", "items": ["Python", "TypeScript", "JavaScript", "SQL"]},
        {"label": "Frameworks", "items": ["FastAPI", "SQLAlchemy/SQLModel", "Pydantic", "React", "Next.js", "Tailwind CSS"]},
        {"label": "Databases", "items": ["PostgreSQL", "SQLite", "Redis"]},
        {"label": "Infrastructure", "items": ["Docker", "GitHub Actions", "AWS (ECS, S3)", "Linux"]},
        {"label": "Tools", "items": ["Git", "httpx", "pytest", "structlog", "Alembic", "Celery"]},
    ]

    return {
        "job_title": job.title,
        "job_company": job.company,
        "name": profile.name,
        "email": profile.email,
        "github": profile.github,
        "linkedin": profile.linkedin,
        "location": profile.location,
        "remote_pref": profile.remote_pref,
        "experience_jobs": experience_jobs,
        "projects": projects,
        "skill_groups": skill_groups,
        "education": education,
    }


async def _run_pdflatex(tex_path: Path, out_dir: Path) -> tuple[int, bytes, bytes]:
    settings = get_settings()
    compiler = settings.latex_compiler

    proc = await asyncio.create_subprocess_exec(
        compiler,
        "-interaction=nonstopmode",
        f"-output-directory={out_dir}",
        str(tex_path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=_PDFLATEX_TIMEOUT)
    except asyncio.TimeoutError:
        proc.kill()
        raise CVCompilationError("pdflatex timed out after 30s")

    return proc.returncode, stdout, stderr


async def render_cv(
    job: Job,
    selected_bullets: dict[str, list[CVBullet]],
    output_dir: Optional[str] = None,
) -> CVGeneration:
    settings = get_settings()
    base_dir = Path(__file__).parent.parent.parent
    templates_dir = base_dir / "templates" / "latex"
    out_dir = Path(output_dir or settings.cv_output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = _make_jinja_env(templates_dir)
    template = env.get_template("main.j2")

    context = _build_context(job, selected_bullets)
    latex_source = template.render(**context)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tex_filename = f"cv_{job.id}_{timestamp}.tex"
    tex_path = out_dir / tex_filename
    tex_path.write_text(latex_source, encoding="utf-8")

    logger.info("renderer.tex_written", job_id=job.id, path=str(tex_path))

    # Compile
    returncode, stdout, stderr = await _run_pdflatex(tex_path, out_dir)

    if returncode != 0:
        logger.error(
            "renderer.pdflatex_failed",
            job_id=job.id,
            returncode=returncode,
            stderr=stderr.decode("utf-8", errors="replace"),
        )
        # Retry once
        logger.info("renderer.retrying")
        returncode, stdout, stderr = await _run_pdflatex(tex_path, out_dir)
        if returncode != 0:
            raise CVCompilationError(
                f"pdflatex failed (exit {returncode}):\n"
                + stderr.decode("utf-8", errors="replace")[-2000:]
            )

    pdf_path = out_dir / tex_filename.replace(".tex", ".pdf")
    if not pdf_path.exists() or pdf_path.stat().st_size < 1024:
        raise CVCompilationError(f"PDF not produced or too small: {pdf_path}")

    logger.info("renderer.pdf_ready", job_id=job.id, size=pdf_path.stat().st_size)

    return CVGeneration(
        job_id=job.id,
        pdf_path=str(pdf_path),
        latex_source=latex_source,
        selected_bullets=[b.content for bullets in selected_bullets.values() for b in bullets],
    )
