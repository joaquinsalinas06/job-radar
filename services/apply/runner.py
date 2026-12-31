"""Batch: tailor a CV per job, then fill/send the application or draft an email."""
import asyncio
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

import structlog
from sqlmodel import Session, col, select

from apps.api.config import get_settings
from apps.api.database import Application, CVGeneration, Job, engine
from services.apply import proposals
from services.apply.approval import file_sha256, fingerprint
from services.apply.forms import FormPlan, applicant_profile, fill_form, form_url
from services.apply.record import write_record
from services.browser.session import browser_context
from services.cv.tailor import build_cv

logger = structlog.get_logger(__name__)


def draft_email(job: Job, pdf_path: str, profile: dict) -> str:
    """A .eml draft you open and send yourself. Nothing is emailed from here."""
    message = EmailMessage()
    message["To"] = job.apply_email or ""
    message["From"] = str(profile.get("email") or "")
    message["Subject"] = f"Postulación: {job.title} - {profile.get('name', '')}"
    message["X-Unsent"] = "1"
    message.set_content(
        f"Hola,\n\nVi la búsqueda de {job.title} en {job.company} y me gustaría postular. "
        f"Adjunto mi CV.\n\nSaludos,\n{profile.get('name', '')}\n"
    )
    message.add_attachment(Path(pdf_path).read_bytes(), maintype="application", subtype="pdf",
                           filename=f"CV - {profile.get('name', 'candidato')}.pdf")
    outbox = Path(get_settings().data_dir) / "outbox"
    outbox.mkdir(parents=True, exist_ok=True)
    path = outbox / f"job_{job.id}.eml"
    path.write_bytes(bytes(message))
    return str(path)


def already_sent(session: Session, job_id: int) -> bool:
    return session.exec(
        select(Application).where(Application.job_id == job_id, Application.status == "sent")
    ).first() is not None


def edited_cv(session: Session, job_id: int) -> CVGeneration | None:
    """The latest CV you built yourself for this job, if its PDF is still there."""
    cv = session.exec(
        select(CVGeneration)
        .where(CVGeneration.job_id == job_id, col(CVGeneration.custom).is_(True))
        .order_by(col(CVGeneration.id).desc())
    ).first()
    return cv if cv and cv.pdf_path and Path(cv.pdf_path).exists() else None


def _save(session: Session, application: Application) -> None:
    application.updated_at = datetime.now(timezone.utc)
    session.add(application)
    session.commit()


def _summary(job: Job, url: str | None, pdf_path: str, plan: FormPlan) -> dict:
    return {"company": job.company, "title": job.title, "form_url": url, "cv": Path(pdf_path).name,
            "answers": plan.filled}


async def _submit(session: Session, application: Application, job: Job, context, send: bool) -> None:
    """Fill the form. Submit only if send is true and you approved this exact version;
    otherwise ask you (by message when the application was started in "auto" mode)."""
    send = send and not get_settings().apply_dry_run
    cv = session.get(CVGeneration, application.cv_generation_id)
    pdf_path = str(Path(cv.pdf_path).resolve())

    def digest_of(plan: FormPlan) -> str:
        return fingerprint(job.id, file_sha256(pdf_path), plan.filled)

    def may_send(plan: FormPlan) -> bool:
        return proposals.approved_digest(session, application.id) == digest_of(plan)

    page = await context.new_page()
    try:
        plan = await fill_form(page, job, pdf_path, send=send, may_send=may_send)
        url = form_url(job)
        application.form_url = url
        application.answers = {"filled": plan.filled, "unknown": plan.unknown}
        application.screenshot_path = plan.screenshot
        application.error = plan.problem or None
        approval = None
        if plan.sent:
            application.status, application.submitted_at = "sent", datetime.now(timezone.utc)
            job.status = "applied"
            session.add(job)
            done = proposals.latest(session, application.id)
            approval = {"code": done.code, "via": done.answered_via, "reply": done.answer_text,
                        "at": done.answered_at.isoformat() if done.answered_at else None} if done else None
        elif plan.problem:
            application.status = "needs_review"
        else:
            application.status = "drafted"
            digest = digest_of(plan)
            if proposals.approved_digest(session, application.id) != digest:
                proposal = proposals.propose(session, application, _summary(job, url, pdf_path, plan), digest,
                                             notify=application.mode == "auto")
                application.answers["notes"] = (
                    f"Esperando tu aprobación: responde «{proposal.code} sí» o apruébala aquí"
                    if proposal.channel != "web" else "Revisa la captura y apruébala para enviarla")
        application.record_dir = write_record(application.id, job, url, pdf_path, plan, approval)
    except Exception as exc:
        logger.error("apply.failed", job_id=job.id, error=str(exc))
        application.status, application.error = "failed", str(exc)[:500]
    finally:
        await page.close()
    _save(session, application)


async def run_batch(job_ids: list[int], action: str, mode: str, report=lambda **_: None) -> list[int]:
    """action: tailor | apply | email. Nothing is submitted here: every complete form waits for your yes.
    mode "auto" asks for it by message (verbatim bullets only); "review" waits for you in the app."""
    created: list[int] = []
    with Session(engine) as session:
        prepared: list[tuple[Application, Job]] = []
        for position, job_id in enumerate(job_ids, start=1):
            job = session.get(Job, job_id)
            if not job or already_sent(session, job_id):
                continue
            report(step="Preparando CV", current=f"{job.title} · {job.company}", done=position - 1, total=len(job_ids))
            application = Application(job_id=job_id, mode=mode)
            try:
                cv = edited_cv(session, job_id)
                if cv:
                    notes = "Se usa el CV que editaste para esta oferta"
                else:
                    cv, _, notes = await build_cv(job, use_llm=mode != "auto")
                    session.add(cv)
                    session.commit()
                application.cv_generation_id = cv.id
                application.answers = {"notes": notes}
                if action == "email":
                    path = draft_email(job, cv.pdf_path, applicant_profile())
                    application.error = None if job.apply_email else "La oferta no indica correo: complétalo"
                    application.answers = {"notes": notes, "draft": path}
                elif action == "apply" and not form_url(job):
                    application.status = "needs_review"
                    application.error = f"En {job.source} envías tú: abre el aviso, adjunta el CV y marca «Ya postulé»"
                elif action == "apply":
                    prepared.append((application, job))
            except Exception as exc:
                logger.error("batch.job_failed", job_id=job_id, error=str(exc))
                application.status, application.error = "failed", str(exc)[:500]
            _save(session, application)
            created.append(application.id)

        if prepared:
            try:
                async with browser_context() as context:
                    for position, (application, job) in enumerate(prepared, start=1):
                        report(step="Llenando formulario", current=f"{job.title} · {job.company}", done=position - 1, total=len(prepared))
                        await _submit(session, application, job, context, send=False)
            except Exception as exc:
                logger.error("batch.browser_failed", error=str(exc))
                for application, _ in prepared:
                    application.status = "failed"
                    application.error = f"No pude abrir el navegador (¿está abierta la ventana de login?): {str(exc)[:200]}"
                    _save(session, application)
    return created


async def send_approved(application_ids: list[int]) -> None:
    """Refill each approved form and submit it, only if what is on the page is what you approved."""
    with Session(engine) as session:
        applications = session.exec(
            select(Application).where(col(Application.id).in_(application_ids), Application.status == "drafted")
        ).all()
        pending = []
        for application in applications:
            job = session.get(Job, application.job_id)
            if job and proposals.approved_digest(session, application.id) and not already_sent(session, job.id):
                pending.append((application, job))
        if not pending:
            return
        for application, job in [(a, j) for a, j in pending if a.mode == "agent"]:
            if not already_sent(session, job.id):
                await _agent_submit(session, application, job)
        pending = [(a, j) for a, j in pending if a.mode != "agent"]
        if not pending:
            return
        async with browser_context() as context:
            for application, job in pending:
                if not already_sent(session, job.id):
                    if sent_today(session) >= get_settings().apply_daily_limit:
                        logger.info("apply.daily_limit_reached")
                        return
                    await _submit(session, application, job, context, send=True)


# "Postular con Claude": the agent fills, you approve, the agent submits that exact version.

def sent_today(session: Session, domain: str | None = None) -> int:
    """Submissions since local midnight; with domain, only those whose form was on that site."""
    from services.apply.agent import session_site

    start = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    rows = session.exec(select(Application.form_url).where(
        Application.status == "sent", col(Application.submitted_at) >= start.astimezone(timezone.utc))).all()
    return len([u for u in rows if domain is None or session_site(u or "") == domain])


_PROFILE_TURN = asyncio.Lock()  # the dedicated profile (your sessions) runs one form at a time


def _profile_lock(url: str):
    """Session portals share your Chrome profile: one at a time, and not while Job Radar reads LinkedIn."""
    from contextlib import AsyncExitStack, asynccontextmanager

    from services.apply.agent import apply_mode
    from services.browser.session import _lock

    @asynccontextmanager
    async def held():
        async with AsyncExitStack() as stack:
            if apply_mode(url) == "session":
                await stack.enter_async_context(_PROFILE_TURN)
                await stack.enter_async_context(_lock())
            yield

    return held()


def _agent_digest(job_id: int, pdf_path: str, answers: dict[str, str]) -> str:
    return fingerprint(job_id, file_sha256(pdf_path), answers)


def _as_plan(result, screenshot: str = "") -> FormPlan:
    return FormPlan(filled=result.answers, unknown=result.needs_you, resume_attached=True, sent=result.submitted,
                    problem=" · ".join(result.needs_you) or (result.notes if result.status == "blocked" else ""),
                    screenshot=screenshot)


async def _agent_prepare(job_id: int, change_note: str | None, report, position: int, total: int) -> int | None:
    from services.apply import agent

    with Session(engine) as session:
        job = session.get(Job, job_id)
        if not job or already_sent(session, job_id):
            return None
        report(step="Claude está llenando", current=f"{job.title} · {job.company}", done=position - 1, total=total)
        application = Application(job_id=job_id, mode="agent")
        url = form_url(job) or job.url
        if not agent.agent_can_apply(url):
            application.status = "needs_review"
            application.error = "Esto no es un aviso con postulación (por ejemplo, un post): abre el enlace y escribe tú"
            _save(session, application)
            return application.id
        try:
            cv = edited_cv(session, job_id)
            if not cv:
                cv, _, _ = await build_cv(job, use_llm=False)
                session.add(cv)
                session.commit()
            application.cv_generation_id, application.form_url = cv.id, url
            _save(session, application)
            pdf_path = str(Path(cv.pdf_path).resolve())
            workdir = Path(get_settings().data_dir) / "applications" / str(application.id)
            async with _profile_lock(url):
                result = await agent.run_agent(job, url, pdf_path, workdir, "prepare", change_note=change_note)
            plan = _as_plan(result)
            application.answers = {"filled": result.answers, "unknown": result.needs_you,
                                   "open": result.open_questions, "notes": result.notes}
            if result.status == "ready" and not result.needs_you:
                application.status = "drafted"
                summary = {"company": job.company, "title": job.title, "form_url": url, "cv": Path(pdf_path).name,
                           "answers": {q: a for q, a in result.answers.items() if q not in result.open_questions},
                           "open_answers": {q: a for q, a in result.answers.items() if q in result.open_questions},
                           "all_answers": result.answers}
                proposal = proposals.propose(session, application, summary,
                                             _agent_digest(job.id, pdf_path, result.answers), notify=True)
                application.answers["notes"] = f"Esperando tu aprobación: «{proposal.code} sí» o apruébala aquí"
            else:
                application.status = "needs_review"
                application.error = (plan.problem or "Claude no pudo completar el formulario") + (
                    f" (se detuvo en {result.stopped_at})" if result.stopped_at else "")
            application.record_dir = write_record(application.id, job, url, pdf_path, plan)
        except Exception as exc:
            if type(exc).__name__ == "QuotaStop":
                raise
            logger.error("agent.prepare_failed", job_id=job_id, error=str(exc))
            application.status, application.error = "failed", str(exc)[:500]
        _save(session, application)
        return application.id


async def run_agent_batch(job_ids: list[int], report=lambda **_: None) -> list[int]:
    """Prepare each chosen job with the agent, a few at a time. Nothing is submitted here."""
    gate = asyncio.Semaphore(max(1, get_settings().agent_concurrency))
    with Session(engine) as session:
        notes = {}
        for job_id in job_ids:  # a change you asked for by message is applied on the next attempt
            for application in session.exec(select(Application).where(Application.job_id == job_id)):
                latest = proposals.latest(session, application.id)
                if latest and latest.status == "changes":
                    notes[job_id] = latest.answer_text
    total = len(job_ids)

    async def one(position: int, job_id: int) -> int | None:
        async with gate:
            return await _agent_prepare(job_id, notes.get(job_id), report, position, total)

    done = await asyncio.gather(*(one(i, j) for i, j in enumerate(job_ids, start=1)), return_exceptions=True)
    for outcome in done:
        if isinstance(outcome, Exception):
            raise outcome  # QuotaStop: the batch shows why it stopped
    return [d for d in done if d]


async def _agent_submit(session: Session, application: Application, job: Job) -> None:
    from services.apply import agent

    proposal = proposals.latest(session, application.id)
    approved = (proposal.summary or {}).get("all_answers") if proposal else None
    if not approved or proposals.approved_digest(session, application.id) != proposal.digest:
        return
    url = application.form_url or form_url(job) or job.url
    settings = get_settings()
    from services.apply.agent import session_site

    over_linkedin = session_site(url) == "linkedin.com" and sent_today(session, "linkedin.com") >= settings.linkedin_daily_limit
    if over_linkedin or sent_today(session) >= settings.apply_daily_limit:
        which = "de LinkedIn" if over_linkedin else "diario"
        application.answers = {**(application.answers or {}), "notes": f"Tope {which} alcanzado: apruébala de nuevo mañana"}
        _save(session, application)
        return
    cv = session.get(CVGeneration, application.cv_generation_id)
    pdf_path = str(Path(cv.pdf_path).resolve())
    workdir = Path(get_settings().data_dir) / "applications" / str(application.id)

    def matches(answers: dict[str, str]) -> bool:
        return proposals.approved_digest(session, application.id) == _agent_digest(job.id, pdf_path, answers)

    try:
        async with _profile_lock(url):
            result = await agent.run_agent(job, url, pdf_path, workdir, "submit", approved=approved,
                                           matches_approval=matches)
    except Exception as exc:
        if type(exc).__name__ == "QuotaStop":
            raise
        logger.error("agent.submit_failed", job_id=job.id, error=str(exc))
        application.status, application.error = "failed", str(exc)[:500]
        _save(session, application)
        return
    approval = {"code": proposal.code, "via": proposal.answered_via, "reply": proposal.answer_text,
                "at": proposal.answered_at.isoformat() if proposal.answered_at else None}
    if result.submitted:
        application.status, application.submitted_at, application.error = "sent", datetime.now(timezone.utc), None
        job.status = "applied"
        session.add(job)
    else:
        application.status = "needs_review"
        application.error = "No se envió: " + (" · ".join(result.needs_you) or result.notes or "revisa el registro") + (
            f" (se detuvo en {result.stopped_at})" if result.stopped_at else "")
    application.record_dir = write_record(application.id, job, url, pdf_path, _as_plan(result), approval)
    _save(session, application)
