"""Batch: tailor a CV per job, then fill/send the application or draft an email."""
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
        async with browser_context() as context:
            for application, job in pending:
                if not already_sent(session, job.id):
                    await _submit(session, application, job, context, send=True)
