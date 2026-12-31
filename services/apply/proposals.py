"""Proposals in the database: ask, read your answer, and say whether a send is approved.

The rule this module enforces: a form is only submitted if you approved this exact version
(same job, same CV, same answers) through your channel or in the app, and the yes has not expired.
"""
from datetime import datetime, timedelta, timezone
from pathlib import Path

import structlog
from sqlmodel import Session, col, select

from apps.api.config import get_settings
from apps.api.database import Application, Proposal
from services.apply.approval import Channel, FileChannel, Reply, new_code, parse_reply, proposal_text

logger = structlog.get_logger(__name__)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)  # SQLite drops the zone


def get_channel() -> Channel:
    settings = get_settings()
    if settings.approval_channel == "file":
        return FileChannel(Path(settings.data_dir) / "approvals", settings.approval_owner)
    raise ValueError(f"Canal de aprobación desconocido: {settings.approval_channel}")


def _unique_code(session: Session) -> str:
    for _ in range(50):
        code = new_code()
        if session.exec(select(Proposal).where(Proposal.code == code)).first() is None:
            return code
    raise RuntimeError("No quedan códigos libres")


def propose(session: Session, application: Application, summary: dict, digest: str,
            notify: bool, channel: Channel | None = None) -> Proposal:
    """Ask for this version. An older pending question for the same application stops counting."""
    for old in session.exec(select(Proposal).where(
            Proposal.application_id == application.id, Proposal.status == "pending")):
        old.status = "superseded"
        session.add(old)
    channel = channel or get_channel()
    proposal = Proposal(code=_unique_code(session), application_id=application.id, digest=digest,
                        summary=summary, channel=channel.name if notify else "web",
                        expires_at=_now() + timedelta(hours=get_settings().approval_ttl_hours))
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    if notify:
        channel.send(proposal.code, proposal_text(proposal.code, summary, proposal.expires_at))
    return proposal


def apply_reply(session: Session, reply: Reply, owner: str) -> Proposal | None:
    """Your reply, word for word. Anyone else's message, a reply without a code, or a late one changes nothing."""
    if reply.sender != owner:
        logger.warning("approval.foreign_sender_ignored")
        return None
    verdict = parse_reply(reply.text)
    if verdict is None:
        logger.info("approval.reply_without_decision")
        return None
    proposal = session.exec(select(Proposal).where(Proposal.code == verdict.code)).first()
    if proposal is None or proposal.status != "pending":
        logger.info("approval.reply_for_closed_or_unknown_code", code=verdict.code)
        return None
    if _now() > _aware(proposal.expires_at):
        proposal.status = "expired"
    else:
        proposal.status = verdict.decision
        proposal.answer_text = reply.text
        proposal.answered_via = proposal.channel
        proposal.answered_at = _now()
    session.add(proposal)
    session.commit()
    return proposal


def poll(session: Session, channel: Channel | None = None) -> list[Proposal]:
    """Read new replies and record them. Returns the proposals that changed."""
    channel = channel or get_channel()
    owner = get_settings().approval_owner
    changed = [p for r in channel.replies() if (p := apply_reply(session, r, owner))]
    expire_old(session)
    return changed


def approve_from_web(session: Session, application_id: int) -> Proposal | None:
    """You ticked it in the app after seeing the capture: that is your yes for the version on screen."""
    proposal = latest(session, application_id)
    if proposal is None or proposal.status != "pending" or _now() > _aware(proposal.expires_at):
        return None
    proposal.status, proposal.answered_via, proposal.answered_at = "approved", "web", _now()
    session.add(proposal)
    session.commit()
    return proposal


def answer_in_app(session: Session, proposal_id: int, approve: bool) -> Proposal | None:
    """Approve or reject one specific proposal from the app. Only the current, unexpired one counts."""
    proposal = session.get(Proposal, proposal_id)
    if (proposal is None or proposal.status != "pending" or _now() > _aware(proposal.expires_at)
            or latest(session, proposal.application_id).id != proposal.id):
        return None
    proposal.status = "approved" if approve else "rejected"
    proposal.answered_via, proposal.answered_at = "web", _now()
    session.add(proposal)
    session.commit()
    return proposal


def latest(session: Session, application_id: int) -> Proposal | None:
    return session.exec(select(Proposal).where(Proposal.application_id == application_id)
                        .order_by(col(Proposal.id).desc())).first()


def approved_digest(session: Session, application_id: int) -> str | None:
    """The fingerprint you said yes to, if that yes still stands."""
    proposal = latest(session, application_id)
    if proposal and proposal.status == "approved" and _now() <= _aware(proposal.expires_at):
        return proposal.digest
    return None


def expire_old(session: Session) -> None:
    for proposal in session.exec(select(Proposal).where(Proposal.status == "pending")):
        if _now() > _aware(proposal.expires_at):
            proposal.status = "expired"
            session.add(proposal)
    session.commit()
