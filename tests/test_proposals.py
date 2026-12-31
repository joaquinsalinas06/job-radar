"""Proposals in the database: only your coded reply, in time, for this exact version, approves a send."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlmodel import Session

from apps.api.database import Application, Job
from services.apply import proposals
from services.apply.approval import FileChannel, Reply


@pytest.fixture
def setup(session: Session, tmp_path):
    job = Job(hash="h1", title="Backend", company="Acme", url="https://x", source="lever")
    session.add(job)
    session.commit()
    application = Application(job_id=job.id, mode="auto")
    session.add(application)
    session.commit()
    return session, application, FileChannel(tmp_path, owner="me")


def _reply(text: str, sender: str = "me") -> Reply:
    return Reply(sender, text, datetime.now(timezone.utc))


def test_coded_yes_approves_that_version(setup) -> None:
    session, application, channel = setup
    proposal = proposals.propose(session, application, {"title": "Backend"}, "d1", notify=True, channel=channel)
    assert proposal.code in channel.outbox.read_text()
    assert proposals.approved_digest(session, application.id) is None
    assert proposals.apply_reply(session, _reply(f"{proposal.code} sí"), "me").status == "approved"
    assert proposals.approved_digest(session, application.id) == "d1"


def test_no_and_changes_do_not_approve(setup) -> None:
    session, application, channel = setup
    for text, status in (("no", "rejected"), ("pon 4500 de sueldo", "changes")):
        proposal = proposals.propose(session, application, {}, "d1", notify=True, channel=channel)
        assert proposals.apply_reply(session, _reply(f"{proposal.code} {text}"), "me").status == status
        assert proposals.approved_digest(session, application.id) is None


def test_someone_else_cannot_approve(setup) -> None:
    session, application, channel = setup
    proposal = proposals.propose(session, application, {}, "d1", notify=True, channel=channel)
    assert proposals.apply_reply(session, _reply(f"{proposal.code} sí", sender="otro"), "me") is None
    assert proposals.approved_digest(session, application.id) is None


def test_late_yes_does_not_count_and_yes_expires(setup) -> None:
    session, application, channel = setup
    proposal = proposals.propose(session, application, {}, "d1", notify=True, channel=channel)
    proposal.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.add(proposal)
    session.commit()
    assert proposals.apply_reply(session, _reply(f"{proposal.code} sí"), "me").status == "expired"
    assert proposals.approved_digest(session, application.id) is None

    fresh = proposals.propose(session, application, {}, "d2", notify=True, channel=channel)
    proposals.apply_reply(session, _reply(f"{fresh.code} sí"), "me")
    fresh.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.add(fresh)
    session.commit()
    assert proposals.approved_digest(session, application.id) is None


def test_a_new_version_replaces_the_old_question(setup) -> None:
    session, application, channel = setup
    old = proposals.propose(session, application, {}, "d1", notify=True, channel=channel)
    new = proposals.propose(session, application, {}, "d2", notify=True, channel=channel)
    assert proposals.apply_reply(session, _reply(f"{old.code} sí"), "me") is None
    proposals.apply_reply(session, _reply(f"{new.code} sí"), "me")
    assert proposals.approved_digest(session, application.id) == "d2"


def test_poll_reads_the_channel(setup) -> None:
    session, application, channel = setup
    proposal = proposals.propose(session, application, {}, "d1", notify=True, channel=channel)
    channel.write_reply(f"{proposal.code} sí")
    assert [p.code for p in proposals.poll(session, channel)] == [proposal.code]
    assert proposals.poll(session, channel) == []


def test_tick_in_the_app_approves_the_pending_version(setup) -> None:
    session, application, channel = setup
    proposals.propose(session, application, {}, "d1", notify=False, channel=channel)
    assert not channel.outbox.exists()  # review mode: no message
    assert proposals.approve_from_web(session, application.id).answered_via == "web"
    assert proposals.approved_digest(session, application.id) == "d1"


async def test_submit_asks_first_and_sends_only_the_approved_version(session: Session, tmp_path, monkeypatch) -> None:
    """End to end through the runner, with a fake form: nothing is submitted until the coded yes."""
    from apps.api.config import get_settings
    from apps.api.database import CVGeneration
    from services.apply import runner
    from services.apply.forms import FormPlan

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    pdf = tmp_path / "cv.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    job = Job(hash="h2", title="Backend", company="Acme", url="https://jobs.lever.co/acme/1", source="lever")
    session.add(job)
    session.commit()
    cv = CVGeneration(job_id=job.id, pdf_path=str(pdf))
    session.add(cv)
    session.commit()
    application = Application(job_id=job.id, mode="auto", cv_generation_id=cv.id)
    session.add(application)
    session.commit()
    clicks = []

    async def fake_fill(page, job, pdf_path, send, may_send=None):
        plan = FormPlan(filled={"Name": "Ana"}, resume_attached=True)
        if send and may_send and may_send(plan):
            clicks.append(job.id)
            plan.sent = True
        return plan

    class Page:
        async def close(self): pass

    class Context:
        async def new_page(self): return Page()

    monkeypatch.setattr(runner, "fill_form", fake_fill)
    try:
        await runner._submit(session, application, job, Context(), send=True)
        assert clicks == [] and application.status == "drafted"
        proposal = proposals.latest(session, application.id)
        outbox = (tmp_path / "approvals" / "outbox.jsonl").read_text()
        assert proposal.status == "pending" and proposal.code in outbox

        proposals.apply_reply(session, _reply(f"{proposal.code} sí"), "me")
        await runner._submit(session, application, job, Context(), send=True)
        assert clicks == [job.id] and application.status == "sent"
        assert (tmp_path / "applications" / str(application.id) / "cv.pdf").exists()
    finally:
        get_settings.cache_clear()
