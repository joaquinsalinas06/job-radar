import re
import asyncio
from pydantic import BaseModel, Field
from services.cv.parser import get_all_bullets, parse_cv
from services.cv.selector import select_bullets
from services.cv.tailor import suggest_bullets
from services.matching.profile import load_profile
from pathlib import Path
from typing import Annotated, Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from jinja2 import Environment, FileSystemLoader
from sqlmodel import Session, select

from apps.api.config import get_settings
from apps.api.database import CVGeneration, Job, get_session
from services.ats.analyzer import analyze_ats
from services.cv.profile_loader import load_cv_profile
from services.cv.renderer import CVCompilationError, compile_latex
from services.cv.tailor import CVValidationError, available_skills, build_cv, pdf_text
from services.knowledge.parser import parse_knowledge_base

from services.llm.claude import run_skill

from services.normalization.skills import canonical, canonical_set

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/cv", tags=["cv"])

SessionDep = Annotated[Session, Depends(get_session)]

_PROMPTS_DIR = Path(__file__).parent.parent.parent.parent / "templates" / "prompts"
_jinja_env = Environment(loader=FileSystemLoader(str(_PROMPTS_DIR)), autoescape=False)


def _load_knowledge_context(settings) -> list[dict]:
    entries = parse_knowledge_base(Path(settings.knowledge_dir))
    result = []
    for e in entries:
        first_line = e.content.strip().splitlines()[0] if e.content.strip() else ""
        title = first_line.lstrip("#").strip() or e.source_file
        result.append({"type": e.chunk_type, "title": title, "content": e.content})
    return result


@router.post("/super-prompt/{job_id}")
async def generate_super_prompt(job_id: int, session: SessionDep) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    settings = get_settings()
    profile = load_cv_profile()
    knowledge_entries = _load_knowledge_context(settings)

    template = _jinja_env.get_template("super_prompt.j2")
    prompt = template.render(job=job, profile=profile, knowledge_entries=knowledge_entries)

    logger.info("cv.super_prompt_generated", job_id=job_id, chars=len(prompt))

    return {
        "job_id": job_id,
        "prompt": prompt,
        "char_count": len(prompt),
        "estimated_tokens": len(prompt) // 4,
        "recommended_model": "Claude Sonnet",
    }


class Pick(BaseModel):
    id: int
    text: str = Field(default="", max_length=600)


class CustomCV(BaseModel):
    bullets: list[Pick] = Field(min_length=1, max_length=60)
    skills: Optional[list[str]] = Field(default=None, max_length=120)


class SuggestBody(BaseModel):
    instructions: str = Field(default="", max_length=2000)


@router.get("/bullets/{job_id}")
async def cv_bullets(job_id: int, session: SessionDep) -> dict:
    """Everything the CV can say, with the deterministic pick pre-selected."""
    job = _job_or_404(session, job_id)
    settings = get_settings()
    bullets = get_all_bullets(parse_cv(settings.knowledge_dir))
    chosen = select_bullets(job, bullets, load_profile(settings.knowledge_dir), 4)
    selected = {(b.section, b.original_index) for items in chosen.values() for b in items}
    return {"skills": available_skills(settings.knowledge_dir), "bullets": [
        {"id": i, "section": b.section, "at": b.company, "role": b.role, "text": b.content,
         "keywords": b.keywords, "selected": (b.section, b.original_index) in selected}
        for i, b in enumerate(bullets) if b.section != "education"
    ]}


@router.post("/suggest/{job_id}")
async def suggest_cv(job_id: int, body: SuggestBody, session: SessionDep) -> dict:
    job = _job_or_404(session, job_id)
    try:
        picks, notes, skills = await suggest_bullets(job, body.instructions)
    except Exception as exc:
        logger.error("cv.suggest_failed", job_id=job_id, error=str(exc))
        raise HTTPException(status_code=502, detail=f"Claude no pudo responder: {exc}")
    return {"bullets": picks, "notes": notes, "skills": skills}


@router.post("/custom/{job_id}")
async def custom_cv(job_id: int, body: CustomCV, session: SessionDep) -> dict:
    job = _job_or_404(session, job_id)
    return await _build_and_save(job, session, picks=[p.model_dump() for p in body.bullets], skills=body.skills)


def _job_or_404(session: Session, job_id: int) -> Job:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


_KEYWORDS_SCHEMA = {
    "type": "object",
    "properties": {"keywords": {"type": "array", "items": {
        "type": "object",
        "properties": {"term": {"type": "string"}, "required": {"type": "boolean"}},
        "required": ["term", "required"],
    }}},
    "required": ["keywords"],
}


def knows(term: str, skills: set[str], knowledge_text: str) -> bool:
    """Whether your own knowledge base already mentions it."""
    if canonical(term) in canonical_set(skills):
        return True
    return re.search(rf"(?<![\w+#]){re.escape(term.lower())}(?![\w+#])", knowledge_text) is not None


@router.post("/keywords/{job_id}")
async def cv_keywords(job_id: int, session: SessionDep) -> dict:
    job = _job_or_404(session, job_id)
    try:
        output = await run_skill("job-keywords", {"job": {
            "title": job.title, "company": job.company, "description": (job.description_clean or "")[:6000],
        }}, _KEYWORDS_SCHEMA)
    except Exception as exc:
        logger.error("cv.keywords_failed", job_id=job_id, error=str(exc))
        raise HTTPException(status_code=502, detail=f"Claude no pudo responder: {exc}")
    base = get_settings().knowledge_dir
    skills = load_profile(base).skills
    text = " ".join(p.read_text(encoding="utf-8") for p in Path(base).rglob("*.md")).lower()
    found = [{"term": k["term"].strip()[:60], "required": k["required"], "known": knows(k["term"].strip(), skills, text)}
             for k in output["keywords"][:20] if k["term"].strip()]
    job.ats_keywords = [k["term"] for k in found]  # the ATS note measures against these from now on
    session.add(job)
    session.commit()
    return {"keywords": found}


class LatexIn(BaseModel):
    latex: str = Field(min_length=50, max_length=60_000)


@router.post("/latex/{job_id}")
async def cv_from_latex(job_id: int, body: LatexIn, session: SessionDep) -> dict:
    """Your CV, your words: compiled as written. It becomes the one used to apply to this job."""
    job = _job_or_404(session, job_id)
    try:
        pdf_path = await compile_latex(job_id, body.latex)
    except (CVCompilationError, FileNotFoundError) as exc:
        logger.error("cv.latex_failed", job_id=job_id, error=str(exc))
        raise HTTPException(status_code=422, detail=f"LaTeX: {exc}")
    ats = analyze_ats(job, body.latex, pdf_text=pdf_text(pdf_path))
    cv = CVGeneration(job_id=job_id, pdf_path=pdf_path, latex_source=body.latex, selected_bullets=[],
                      ats_score=ats.ats_score, custom=True)
    session.add(cv)
    session.commit()
    session.refresh(cv)
    return {"id": cv.id, "job_id": job_id, "pdf_path": pdf_path, "ats_score": ats.ats_score,
            "keyword_coverage": ats.keyword_coverage, "missing_keywords": ats.missing_keywords,
            "formatting_issues": ats.formatting_issues, "notes": "", "bullets_selected": 0, "provider_used": "tú"}


@router.post("/generate/{job_id}")
async def generate_cv(job_id: int, session: SessionDep) -> dict:
    return await _build_and_save(_job_or_404(session, job_id), session)


async def _build_and_save(job: Job, session: Session, picks: Optional[list[dict]] = None,
                          skills: Optional[list[str]] = None) -> dict:
    job_id = job.id
    try:
        cv_gen, ats, notes = await build_cv(job, picks=picks, skills=skills)
    except CVValidationError as exc:
        raise HTTPException(status_code=422, detail={"message": "CV validation failed", "violations": exc.violations})
    except (CVCompilationError, FileNotFoundError) as exc:
        logger.error("cv.generation_failed", job_id=job_id, error=str(exc))
        raise HTTPException(status_code=500, detail=f"CV generation failed: {exc}")

    cv_gen.custom = picks is not None
    session.add(cv_gen)
    session.commit()
    session.refresh(cv_gen)
    logger.info("cv.generated", job_id=job_id, cv_id=cv_gen.id, ats_score=ats.ats_score)

    return {
        "id": cv_gen.id,
        "job_id": job_id,
        "pdf_path": cv_gen.pdf_path,
        "ats_score": ats.ats_score,
        "keyword_coverage": ats.keyword_coverage,
        "missing_keywords": ats.missing_keywords,
        "formatting_issues": ats.formatting_issues,
        "notes": notes,
        "bullets_selected": len(cv_gen.selected_bullets or []),
        "provider_used": get_settings().ai_provider,
    }


@router.get("/{cv_id}/pdf")
async def get_pdf(cv_id: int, session: SessionDep) -> FileResponse:
    cv = session.get(CVGeneration, cv_id)
    if not cv or not cv.pdf_path:
        raise HTTPException(status_code=404, detail="CV not found")
    pdf = Path(cv.pdf_path)
    if not pdf.exists():
        raise HTTPException(status_code=404, detail="PDF file missing from disk")
    return FileResponse(
        path=str(pdf),
        media_type="application/pdf",
        filename=f"cv_job{cv.job_id}.pdf",
        content_disposition_type="inline",  # previewed inside the app
    )


@router.get("/{cv_id}/latex")
async def get_latex(cv_id: int, session: SessionDep) -> dict:
    cv = session.get(CVGeneration, cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="CV not found")
    return {"id": cv_id, "latex_source": cv.latex_source}


@router.get("/{cv_id}/ats")
async def get_ats(cv_id: int, session: SessionDep) -> dict:
    cv = session.get(CVGeneration, cv_id)
    if not cv:
        raise HTTPException(status_code=404, detail="CV not found")
    job = session.get(Job, cv.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    extracted = pdf_text(cv.pdf_path) if cv.pdf_path else None
    ats = analyze_ats(job, cv.latex_source or "", pdf_text=extracted)
    return {
        "cv_id": cv_id,
        "job_id": cv.job_id,
        "ats_score": ats.ats_score,
        "keyword_coverage": ats.keyword_coverage,
        "missing_keywords": ats.missing_keywords,
        "formatting_issues": ats.formatting_issues,
    }


@router.post("/generate-all/{job_id}")
async def generate_all(job_id: int, session: SessionDep) -> dict:
    """Run super-prompt generation and LLM-direct generation in parallel."""
    super_task = generate_super_prompt(job_id, session)
    llm_task = generate_cv(job_id, session)

    super_result, llm_result = await asyncio.gather(super_task, llm_task, return_exceptions=True)

    return {
        "job_id": job_id,
        "super_prompt": super_result if not isinstance(super_result, Exception) else {"error": str(super_result)},
        "llm_direct": llm_result if not isinstance(llm_result, Exception) else {"error": str(llm_result)},
    }


@router.get("/history")
async def list_cvs(session: SessionDep) -> list[dict]:
    rows = session.exec(
        select(CVGeneration, Job).where(CVGeneration.job_id == Job.id).order_by(CVGeneration.id.desc())
    ).all()
    return [
        {
            "id": cv.id,
            "job_id": cv.job_id,
            "ats_score": cv.ats_score,
            "pdf_path": cv.pdf_path,
            "created_at": cv.created_at,
            "custom": cv.custom,
            "title": job.title,
            "company": job.company,
        }
        for cv, job in rows
    ]
