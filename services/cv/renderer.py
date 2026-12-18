import asyncio
import re
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import structlog
from jinja2 import Environment, FileSystemLoader

from apps.api.config import get_settings
from apps.api.database import CVGeneration, Job
from services.cv.parser import CVBullet, parse_cv
from services.cv.profile_loader import load_cv_profile
from services.cv.spelling import apply_spellings
from services.normalization.skills import canonical, canonical_set

logger = structlog.get_logger(__name__)

_PDFLATEX_TIMEOUT = 30
_SKILLS_PER_LINE = 9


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


_LATEX_ESCAPES = {
    "\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#",
    "_": r"\_", "{": r"\{", "}": r"\}", "~": r"\textasciitilde{}", "^": r"\textasciicircum{}",
    "→": r"$\rightarrow$",
}


def latex_escape(value: object) -> str:
    return "".join(_LATEX_ESCAPES.get(c, c) for c in str(value or ""))


_HEADINGS = {
    "en": {"experience": "Experience", "projects": "Projects", "skills": "Skills", "education": "Education", "present": "Present"},
    "es": {"experience": "Experiencia", "projects": "Proyectos", "skills": "Habilidades", "education": "Educación", "present": "Actualidad"},
}


def _build_context(
    job: Job,
    selected_bullets: dict[str, list[CVBullet]],
    knowledge_dir: Optional[str] = None,
    spellings: Optional[dict[str, str]] = None,
    skills: Optional[list[str]] = None,
) -> dict:
    """Build the Jinja2 template context. Every fact comes from the knowledge base."""
    profile = load_cv_profile()
    sections = {s.name: s for s in parse_cv(knowledge_dir or get_settings().knowledge_dir)}

    headings = _HEADINGS.get(profile.cv_language, _HEADINGS["en"])

    def entries(name: str) -> list:
        return sections[name].entries if name in sections else []

    def bullets_for(name: str, source: str) -> list[dict]:
        return [
            {"content": latex_escape(b.content)}
            for b in selected_bullets.get(name, [])
            if b.source == source
        ]

    def field(meta: dict, key: str) -> str:
        return latex_escape(meta.get(key))

    # Every employer stays on the CV, even with no selected bullets: no invented gaps.
    experience_jobs = [
        {
            **{k: field(e.metadata, k) for k in ("company", "role", "start_date", "location")},
            "end_date": field(e.metadata, "end_date") or (headings["present"] if e.metadata.get("start_date") else ""),
            "bullets": bullets_for("experience", e.source),
        }
        for e in entries("experience")
    ]
    # Current jobs first, then the most recent.
    experience_jobs.sort(key=lambda j: (j["end_date"] == headings["present"], j["start_date"]), reverse=True)

    projects = [
        {
            "name": field(e.metadata, "name"),
            "url": e.metadata.get("url"),
            "url_display": latex_escape(str(e.metadata.get("url") or "").removeprefix("https://")),
            "bullets": bullets,
        }
        for e in entries("projects")
        if (bullets := bullets_for("projects", e.source))
    ]

    education = [
        {
            **{k: field(e.metadata, k) for k in
               ("degree", "institution", "start_date", "end_date", "location", "gpa", "note")},
            "bullets": bullets_for("education", e.source),
        }
        for e in entries("education")
    ]

    # A long skill dump pushes the CV to a second page: what the job asks for goes first.
    wanted = canonical_set([*(getattr(job, "stack", None) or []), *(getattr(job, "ats_keywords", None) or [])])
    pending = dict(spellings or {})  # use the job's wording once ("React" -> "React.js")
    rank = {name.lower(): i for i, name in enumerate(skills or [])}

    def shown(items: list[str]) -> list[str]:
        if skills is not None:  # a chosen list: exactly those, in that order of relevance
            return sorted((i for i in items if i.lower() in rank), key=lambda i: rank[i.lower()])
        return sorted(items, key=lambda i: canonical(i) not in wanted)[:_SKILLS_PER_LINE]

    skill_groups = [
        {"label": latex_escape(label or "Skills"), "items": [latex_escape(apply_spellings(i, pending)) for i in chosen]}
        for e in entries("skills")
        for label, items in e.groups.items()
        if (chosen := shown(items))
    ]

    return {
        "headings": headings,
        "job_title": " ".join(job.title.split()),
        "job_company": " ".join(job.company.split()),
        "name": latex_escape(profile.name),
        "email": profile.email,
        "email_display": latex_escape(profile.email),
        "phone": latex_escape(profile.phone),
        "github": profile.github,
        "github_display": latex_escape(profile.github),
        "linkedin": profile.linkedin,
        "linkedin_display": latex_escape(profile.linkedin),
        "location": latex_escape(profile.location),
        "remote_pref": latex_escape(profile.remote_pref),
        "experience_jobs": experience_jobs,
        "projects": projects,
        "skill_groups": skill_groups,
        "education": education,
    }


def _sandbox(out_dir: Path) -> list[str]:
    """LaTeX can \\input any file and print it into the PDF: hide the home folder from it (macOS).

    ponytail: no-op outside macOS; there, run the API in the Docker container.
    """
    if not shutil.which("sandbox-exec"):
        return []
    profile = (
        "(version 1)(allow default)(deny network*)"
        f'(deny file-read-data (subpath "{Path.home().resolve()}"))'
        f'(allow file-read-data (subpath "{out_dir.resolve()}"))'
    )
    return ["sandbox-exec", "-p", profile]


async def _run_pdflatex(tex_path: Path) -> tuple[int, bytes, bytes]:
    settings = get_settings()
    compiler = settings.latex_compiler

    proc = await asyncio.create_subprocess_exec(
        *_sandbox(tex_path.parent),
        compiler,
        "-no-shell-escape",
        "-interaction=nonstopmode",
        tex_path.name,
        cwd=tex_path.parent,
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
    spellings: Optional[dict[str, str]] = None,
    skills: Optional[list[str]] = None,
) -> CVGeneration:
    settings = get_settings()
    base_dir = Path(__file__).parent.parent.parent
    templates_dir = base_dir / "templates" / "latex"
    out_dir = Path(output_dir or settings.cv_output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    env = _make_jinja_env(templates_dir)
    template = env.get_template("main.j2")

    context = _build_context(job, selected_bullets, spellings=spellings, skills=skills)
    latex_source = template.render(**context)

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    tex_filename = f"cv_{job.id}_{timestamp}.tex"
    tex_path = out_dir / tex_filename
    tex_path.write_text(latex_source, encoding="utf-8")

    logger.info("renderer.tex_written", job_id=job.id, path=str(tex_path))

    # Compile
    returncode, stdout, stderr = await _run_pdflatex(tex_path)

    if returncode != 0:
        logger.error(
            "renderer.pdflatex_failed",
            job_id=job.id,
            returncode=returncode,
            stderr=stderr.decode("utf-8", errors="replace"),
        )
        # Retry once
        logger.info("renderer.retrying")
        returncode, stdout, stderr = await _run_pdflatex(tex_path)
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


async def compile_latex(job_id: int, source: str, output_dir: Optional[str] = None) -> str:
    """Compiles LaTeX you wrote yourself. Returns the PDF path or raises with the first error."""
    out_dir = Path(output_dir or get_settings().cv_output_dir) / f"job_{job_id}"
    out_dir.mkdir(parents=True, exist_ok=True)
    tex_path = out_dir / f"cv_{job_id}_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')}.tex"
    tex_path.write_text(source, encoding="utf-8")
    returncode, stdout, _ = await _run_pdflatex(tex_path)
    pdf_path = tex_path.with_suffix(".pdf")
    if returncode != 0 or not pdf_path.exists():
        lines = stdout.decode("utf-8", errors="replace").splitlines()
        first = next((i for i, line in enumerate(lines) if line.startswith("!")), None)
        raise CVCompilationError(" ".join(lines[first:first + 6]) if first is not None else "pdflatex no generó el PDF")
    return str(pdf_path)
