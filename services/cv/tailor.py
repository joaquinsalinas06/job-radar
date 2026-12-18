"""One CV for one job: select → (optionally) rephrase with Claude → validate → PDF → ATS."""
import re
import subprocess
from dataclasses import replace
from pathlib import Path

import structlog

from apps.api.config import get_settings
from apps.api.database import CVGeneration, Job
from services.ats.analyzer import ATSResult, analyze_ats
from services.cv.parser import CVBullet, get_all_bullets, parse_cv
from services.cv.profile_loader import load_cv_profile
from services.cv.renderer import render_cv
from services.cv.selector import room_for, select_bullets
from services.cv.spelling import job_spellings
from services.cv.validator import validate_cv
from services.extraction.regex_extractors import extract_tech
from services.knowledge.parser import parse_knowledge_base
from services.llm.claude import claude_available, run_skill
from services.matching.profile import load_profile

logger = structlog.get_logger(__name__)

_MAX_PER_SECTION = 4
_SCHEMA = {
    "type": "object",
    "properties": {
        "bullets": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": {"type": "integer"}, "text": {"type": "string"}},
            "required": ["id", "text"],
        }},
        "skills": {"type": "array", "items": {"type": "string"}},
        "notes": {"type": "string"},
    },
    "required": ["bullets", "skills"],
}


def available_skills(knowledge_dir: str) -> list[str]:
    return [item for section in parse_cv(knowledge_dir) if section.name == "skills"
            for entry in section.entries for items in entry.groups.values() for item in items]


def only_mine(chosen: list[str], mine: list[str]) -> list[str] | None:
    """Claude picks skills; only ones you listed survive. Too few means the pick is unusable."""
    exact = {s.lower(): s for s in mine}
    kept = list(dict.fromkeys(exact[c.lower()] for c in chosen if c.lower() in exact))
    return kept if len(kept) >= min(8, len(mine)) else None


_MIN_PER_EMPLOYER = 2


def keep_every_employer(selected: dict[str, list[CVBullet]], bullets: list[CVBullet]) -> None:
    """A job with no achievements looks like you did nothing there: top it up, whatever was picked."""
    chosen = selected.setdefault("experience", [])
    for source in dict.fromkeys(b.source for b in bullets if b.section == "experience"):
        have = {b.original_index for b in chosen if b.source == source}
        spare = [b for b in bullets if b.section == "experience" and b.source == source and b.original_index not in have]
        chosen += spare[: max(0, _MIN_PER_EMPLOYER - len(have))]


class CVValidationError(ValueError):
    def __init__(self, violations: list[str]) -> None:
        super().__init__("; ".join(violations))
        self.violations = violations


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w{4,}", text.lower())}


def validate_rewrite(original: str, rewritten: str) -> list[str]:
    """Deterministic guard against invented facts. It cannot catch every embellishment,
    which is why unattended applications use the original bullets only."""
    problems = []
    new_numbers = set(re.findall(r"\d+(?:[.,]\d+)?", rewritten)) - set(re.findall(r"\d+(?:[.,]\d+)?", original))
    if new_numbers:
        problems.append(f"new numbers: {sorted(new_numbers)}")
    new_tech = set(extract_tech(rewritten)) - set(extract_tech(original))
    if new_tech:
        problems.append(f"new technologies: {sorted(new_tech)}")
    if len(rewritten) > len(original) * 1.35 + 20:
        problems.append("much longer than the original")
    original_words = _words(original)
    if original_words and len(_words(rewritten) & original_words) / len(original_words) < 0.4:
        problems.append("says something different from the original")
    return problems


async def _rephrase(job: Job, bullets: list[CVBullet], instructions: str = "") -> tuple[dict[str, list[CVBullet]], str, list[str] | None]:
    mine = available_skills(get_settings().knowledge_dir)
    output = await run_skill("cv-tailor", {
        "job": {"title": job.title, "company": job.company, "description": (job.description_clean or "")[:5000]},
        "max_per_employer": _MAX_PER_SECTION,
        "max_project_bullets": _MAX_PER_SECTION - 1,
        "instructions": instructions,
        "available_skills": mine,
        "bullets": [{"id": i, "section": b.section, "at": b.company, "text": b.content} for i, b in enumerate(bullets)],
    }, _SCHEMA)
    selected: dict[str, list[CVBullet]] = {}
    for item in output["bullets"]:
        if not 0 <= item["id"] < len(bullets):
            continue
        original = bullets[item["id"]]
        section = selected.setdefault(original.section, [])
        _, source, limit = room_for(original, _MAX_PER_SECTION)
        taken = sum(1 for b in section if source is None or b.source == source)
        if taken >= limit or any(b.original_index == original.original_index for b in section):
            continue
        text = " ".join(item["text"].split())
        if problems := validate_rewrite(original.content, text):
            logger.warning("cv.rewrite_rejected", problems=problems)
            text = original.content
        section.append(replace(original, content=text))
    keep_every_employer(selected, bullets)
    # education is never filtered
    selected["education"] = [b for b in bullets if b.section == "education"]
    return selected, output.get("notes", ""), only_mine(output.get("skills", []), mine)


def pdf_text(path: str) -> str | None:
    try:
        result = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True, timeout=30)
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        logger.error("cv.pdftotext_failed", error=str(exc))
        return None
    return result.stdout if result.returncode == 0 else None


async def suggest_bullets(job: Job, instructions: str = "") -> tuple[list[dict], str, list[str] | None]:
    """Claude proposes which bullets to use (and how to phrase them); nothing is rendered."""
    bullets = get_all_bullets(parse_cv(get_settings().knowledge_dir))
    ids = {(b.section, b.original_index): i for i, b in enumerate(bullets)}
    selected, notes, skills = await _rephrase(job, bullets, instructions)
    picked = [{"id": ids[(b.section, b.original_index)], "text": b.content}
              for section, items in selected.items() if section != "education" for b in items]
    return picked, notes, skills


def selection_from_picks(bullets: list[CVBullet], picks: list[dict]) -> dict[str, list[CVBullet]]:
    """Your own choice, order and wording from the CV editor."""
    selected: dict[str, list[CVBullet]] = {}
    for pick in picks:
        if not 0 <= pick["id"] < len(bullets):
            continue
        original = bullets[pick["id"]]
        text = " ".join(str(pick.get("text") or original.content).split())
        selected.setdefault(original.section, []).append(replace(original, content=text))
    selected["education"] = [b for b in bullets if b.section == "education"]
    return selected


async def build_cv(job: Job, use_llm: bool = True, picks: list[dict] | None = None,
                   skills: list[str] | None = None) -> tuple[CVGeneration, ATSResult, str]:
    """Returns (unsaved CVGeneration, ATS report, notes). Raises on invented content."""
    settings = get_settings()
    bullets = get_all_bullets(parse_cv(settings.knowledge_dir))
    knowledge = parse_knowledge_base(Path(settings.knowledge_dir))

    originals = validate_cv("\n".join(f"\\item {b.content}" for b in bullets), knowledge)
    if not originals.valid:
        raise CVValidationError(originals.violations)

    notes = ""
    selected = select_bullets(job, bullets, load_profile(settings.knowledge_dir), _MAX_PER_SECTION)
    if picks is not None:
        selected = selection_from_picks(bullets, picks)
    elif use_llm and settings.ai_provider == "claude" and claude_available():
        try:
            selected, notes, skills = await _rephrase(job, bullets)
        except Exception as exc:
            logger.error("cv.tailor_failed_using_originals", job_id=job.id, error=str(exc))
            notes = f"Claude no respondió; CV con tus bullets originales ({exc})"

    spellings = job_spellings(job.description_clean or "", job.stack or [])
    cv = await render_cv(job, selected, output_dir=str(Path(settings.cv_output_dir) / f"job_{job.id}"), spellings=spellings, skills=skills)

    extracted = pdf_text(cv.pdf_path)
    report = analyze_ats(job, cv.latex_source, pdf_text=extracted)
    if extracted is not None:
        profile = load_cv_profile()
        flat = " ".join(extracted.split())
        for label, value in (("nombre", profile.name), ("email", profile.email)):
            if value and value not in flat:
                report.formatting_issues.append(f"El {label} no se lee en el texto del PDF")
    cv.ats_score = report.ats_score
    return cv, report, notes
