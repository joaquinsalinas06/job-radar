"""Fill a one-page application form (Greenhouse, Lever, Ashby) and, only if safe, submit it.

Answers come exclusively from knowledge/profile.md. Anything unknown stops the send.
LinkedIn Easy Apply and Workday are multi-step and are left to you.
"""
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import frontmatter
import structlog

from apps.api.config import get_settings
from apps.api.database import Job

logger = structlog.get_logger(__name__)

_CONFIRMATION = re.compile(r"thank you for (your )?(applying|application|interest)|application (was )?(submitted|received)|gracias por (postular|tu postulaci)|postulaci[oó]n (enviada|recibida)", re.I)
_CAPTCHA = "iframe[src*='recaptcha/api2/anchor'], iframe[src*='recaptcha/api2/bframe'], iframe[src*='hcaptcha.com'], iframe[src*='challenges.cloudflare.com']"

# Reads every form control with its visible label.
_COLLECT_JS = """
() => [...document.querySelectorAll('input, textarea, select')].map((el, i) => {
  if (['hidden', 'submit', 'button', 'search'].includes(el.type)) return null;
  el.setAttribute('data-jr', i);
  const byFor = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
  const box = el.closest('label, .application-question, .field, fieldset, [class*="field"]');
  const label = (byFor && byFor.innerText) || el.getAttribute('aria-label')
    || (box && box.innerText) || el.placeholder || el.name || '';
  const visible = el.type === 'file' || !!(el.offsetWidth || el.offsetHeight);
  const required = el.required || el.getAttribute('aria-required') === 'true' || /[*✱]/.test(label);
  return visible ? { i, tag: el.tagName.toLowerCase(), type: el.type, required,
    combo: el.getAttribute('role') === 'combobox', name: el.name || '', label: label.trim().slice(0, 200) } : null;
}).filter(Boolean)
"""


@dataclass
class FormPlan:
    filled: dict[str, str] = field(default_factory=dict)
    unknown: list[str] = field(default_factory=list)
    resume_attached: bool = False
    captcha: bool = False
    sent: bool = False
    awaiting_approval: bool = False  # complete, but you have not approved this exact version
    problem: str = ""
    screenshot: str = ""


def applicant_profile() -> dict:
    return frontmatter.load(str(Path(get_settings().knowledge_dir) / "profile.md")).metadata


def is_placeholder(profile: dict) -> bool:
    name, email = str(profile.get("name") or ""), str(profile.get("email") or "")
    return not name or name == "Your Name" or not email or email.endswith("@example.com")


def form_url(job: Job) -> str | None:
    """Where the application form lives, or None if this platform is not automated."""
    if job.source == "greenhouse" and job.source_id:
        slug = job.company.lower().replace(" ", "")
        return f"https://job-boards.greenhouse.io/{slug}/jobs/{job.source_id}"
    if job.source == "lever":
        return job.url.rstrip("/") + "/apply"
    if job.source == "ashby":
        return job.url.rstrip("/") + "/application"
    return None


def answer_for(label: str, profile: dict) -> str | None:
    text = " ".join(label.lower().replace("*", " ").replace("✱", " ").split())
    # Your own answers first: application_answers: {"salary expectation": "..."}
    for question, answer in (profile.get("application_answers") or {}).items():
        if str(question).lower() in text:
            return str(answer)
    full_name = str(profile.get("name") or "")
    first, _, last = full_name.partition(" ")
    linkedin, github = profile.get("linkedin"), profile.get("github")
    rules = (
        (r"first name|^nombres?\b", first),
        (r"last name|surname|apellido", last),
        (r"preferred name", first),
        (r"full name|^name\b|nombre completo", full_name),
        (r"e-?mail|correo", profile.get("email")),
        (r"phone|tel[eé]fono|celular", profile.get("phone")),
        (r"linkedin", f"https://www.linkedin.com/in/{linkedin}" if linkedin else None),
        (r"github", f"https://github.com/{github}" if github else None),
        (r"^(current )?location\b|^city\b|ciudad|ubicaci", profile.get("location")),
    )
    # Long labels are real questions ("will you need a visa for this location?"): don't guess.
    if len(text) > 60:
        return None
    for pattern, value in rules:
        if re.search(pattern, text):
            return str(value) if value else None
    return None


def blocking_reasons(plan: FormPlan, profile: dict) -> list[str]:
    reasons = []
    if is_placeholder(profile):
        reasons.append("knowledge/profile.md todavía tiene datos de ejemplo")
    if plan.captcha:
        reasons.append("hay un captcha: complétalo tú")
    if plan.unknown:
        reasons.append("preguntas sin respuesta: " + "; ".join(plan.unknown[:5]))
    if not plan.resume_attached:
        reasons.append("no pude adjuntar el CV")
    return reasons


async def fill_form(page, job: Job, pdf_path: str, send: bool,
                    may_send: Callable[[FormPlan], bool] | None = None) -> FormPlan:
    """Submits only if send is true AND may_send says you approved exactly what is on the page."""
    plan = FormPlan()
    profile = applicant_profile()
    await page.goto(form_url(job), timeout=60_000)
    await page.wait_for_timeout(3_000)

    for control in await page.evaluate(_COLLECT_JS):
        locator = page.locator(f"[data-jr='{control['i']}']")
        label = control["label"].split("\n")[0] or control["name"]
        try:
            if control["type"] == "file":
                if not plan.resume_attached and re.search(r"resume|cv|curr[ií]c", f"{control['label']} {control['name']}", re.I):
                    await locator.set_input_files(pdf_path)
                    plan.resume_attached = True
                elif control["required"]:
                    plan.unknown.append(label)
                continue
            value = answer_for(label, profile)
            simple = control["type"] not in ("radio", "checkbox") and not control["combo"]
            if value and control["tag"] == "select":
                await locator.select_option(label=value)
                plan.filled[label] = value
            elif value and simple:
                await locator.fill(value)
                plan.filled[label] = value
            elif control["required"]:
                plan.unknown.append(label)
        except Exception as exc:
            logger.error("apply.field_failed", job_id=job.id, field=label, error=str(exc))
            if control["required"]:
                plan.unknown.append(label)

    plan.captcha = await page.locator(_CAPTCHA).count() > 0
    shots = Path(get_settings().data_dir) / "applications"
    shots.mkdir(parents=True, exist_ok=True)
    plan.screenshot = str(shots / f"job_{job.id}.png")
    await page.screenshot(path=plan.screenshot, full_page=True)

    reasons = blocking_reasons(plan, profile)
    if reasons:
        plan.problem = " · ".join(reasons)
        return plan
    if not send:
        return plan
    if may_send is None or not may_send(plan):
        plan.awaiting_approval = True
        return plan

    button = page.get_by_role("button", name=re.compile(r"submit|apply|enviar|postular", re.I)).last
    await button.click()
    await page.wait_for_timeout(8_000)  # never click twice: a duplicate application is worse
    if _CONFIRMATION.search(await page.inner_text("body")):
        plan.sent = True
    else:
        plan.problem = "Se hizo clic en enviar pero no vi confirmación: revísalo a mano antes de reintentar"
    await page.screenshot(path=plan.screenshot, full_page=True)
    return plan
