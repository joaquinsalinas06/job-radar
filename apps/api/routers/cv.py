import asyncio
from pathlib import Path
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from jinja2 import Environment, FileSystemLoader
from sqlmodel import Session, select

from apps.api.config import get_settings
from apps.api.database import CVGeneration, KnowledgeEntry, Job, get_session
from services.ats.analyzer import analyze_ats
from services.cv.parser import parse_cv, get_all_bullets
from services.cv.profile_loader import load_cv_profile
from services.cv.renderer import CVCompilationError, render_cv
from services.cv.selector import select_bullets
from services.cv.validator import validate_cv
from services.knowledge.parser import parse_knowledge_base
from services.matching.profile import load_profile

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/cv", tags=["cv"])

SessionDep = Annotated[Session, Depends(get_session)]

_PROMPTS_DIR = Path(__file__).parent.parent.parent.parent / "templates" / "prompts"
_jinja_env = Environment(loader=FileSystemLoader(str(_PROMPTS_DIR)), autoescape=False)


def _get_base_tex() -> str:
    base = Path(__file__).parent.parent.parent.parent
    return str(base / "templates" / "latex" / "base.tex")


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
        "recommended_model": "Claude Sonnet 4.5 or GPT-4o",
    }


@router.post("/generate/{job_id}")
async def generate_cv(job_id: int, session: SessionDep) -> dict:
    job = session.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    settings = get_settings()

    # Parse CV and knowledge base
    try:
        sections = parse_cv(_get_base_tex())
    except Exception as exc:
        logger.error("cv.parse_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=f"CV parse failed: {exc}")

    all_bullets = get_all_bullets(sections)
    profile = load_profile(settings.knowledge_dir)

    # Select relevant bullets
    selected = select_bullets(job, all_bullets, profile)

    # Load knowledge entries for validation
    knowledge_entries = session.exec(select(KnowledgeEntry)).all()
    if not knowledge_entries:
        # Fall back to parsing directly
        from services.knowledge.parser import parse_knowledge_base
        entries_raw = parse_knowledge_base(Path(settings.knowledge_dir))
        knowledge_entries = entries_raw  # type: ignore

    # Validate — anti-hallucination check
    validation = validate_cv(
        "\n".join(b.content for bullets in selected.values() for b in bullets),
        list(knowledge_entries),
    )
    if not validation.valid:
        for v in validation.violations:
            logger.error("cv.validation_violation", violation=v)
        raise HTTPException(
            status_code=422,
            detail={
                "message": "CV validation failed: generated content not in knowledge base",
                "violations": validation.violations,
            },
        )

    # Render
    out_dir = Path(settings.cv_output_dir) / f"job_{job_id}"
    try:
        cv_gen = await render_cv(job, selected, output_dir=str(out_dir))
    except CVCompilationError as exc:
        raise HTTPException(status_code=500, detail=f"PDF compilation failed: {exc}")

    # ATS analysis
    ats = analyze_ats(job, cv_gen.latex_source)
    cv_gen.ats_score = ats.ats_score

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
    ats = analyze_ats(job, cv.latex_source or "")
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
    cvs = session.exec(select(CVGeneration)).all()
    return [
        {
            "id": cv.id,
            "job_id": cv.job_id,
            "ats_score": cv.ats_score,
            "pdf_path": cv.pdf_path,
            "created_at": cv.created_at,
        }
        for cv in cvs
    ]
