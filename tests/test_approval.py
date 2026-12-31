"""Approval before each send: reply parsing, fingerprints, the test channel and the send lock."""
import asyncio
from datetime import datetime, timedelta, timezone

import pytest

from apps.api.config import get_settings
from services.apply import forms
from services.apply.approval import FileChannel, fingerprint, parse_reply, proposal_text


@pytest.mark.parametrize("text", ["A123 sí", "a123 si", "A123: ok", "A123 Sí!", "  A123, dale"])
def test_yes_with_code_approves(text: str) -> None:
    verdict = parse_reply(text)
    assert verdict and verdict.code == "A123" and verdict.decision == "approved"


@pytest.mark.parametrize("text", ["A123 no", "A123 No.", "a123 cancela"])
def test_no_with_code_rejects(text: str) -> None:
    verdict = parse_reply(text)
    assert verdict and verdict.decision == "rejected"


def test_other_text_is_a_change_request_kept_as_written() -> None:
    verdict = parse_reply("A123 cambia el sueldo a 4500 y quita el párrafo final")
    assert verdict and verdict.decision == "changes"
    assert verdict.note == "cambia el sueldo a 4500 y quita el párrafo final"


@pytest.mark.parametrize("text", ["sí", "ok dale", "A123", "A12 sí", "envíala", ""])
def test_without_a_valid_code_nothing_is_decided(text: str) -> None:
    assert parse_reply(text) is None


def test_fingerprint_covers_job_cv_and_every_answer() -> None:
    base = fingerprint(1, "cv-a", {"Name": "Ana", "Email": "a@x.com"})
    assert base == fingerprint(1, "cv-a", {"Email": "a@x.com", "Name": "Ana"})  # order does not matter
    assert base != fingerprint(2, "cv-a", {"Name": "Ana", "Email": "a@x.com"})
    assert base != fingerprint(1, "cv-b", {"Name": "Ana", "Email": "a@x.com"})
    assert base != fingerprint(1, "cv-a", {"Name": "Ana", "Email": "b@x.com"})


def test_proposal_text_says_how_to_answer() -> None:
    text = proposal_text("A123", {"title": "Backend", "company": "Acme", "answers": {"Salary": "4500"},
                                  "open_answers": {"Why us?": "Porque..."}}, datetime.now(timezone.utc))
    assert "[A123] Backend · Acme" in text and "A123 sí" in text and "Escribí: Porque..." in text


def test_file_channel_reads_each_reply_once_and_only_whole_lines(tmp_path) -> None:
    channel = FileChannel(tmp_path, owner="me")
    channel.send("A123", "hola")
    assert "A123" in channel.outbox.read_text()
    channel.write_reply("A123 sí")
    with channel.inbox.open("a") as f:
        f.write('{"from": "me", "text": "A124 sí"')  # still being written
    replies = channel.replies()
    assert [(r.sender, r.text) for r in replies] == [("me", "A123 sí")]
    assert channel.replies() == []


# The lock inside the form filler: no approval, no click.

class _Locator:
    def __init__(self, page): self.page = page
    async def set_input_files(self, path): self.page.attached = path
    async def count(self): return 0
    async def fill(self, value): pass
    @property
    def last(self): return self
    async def click(self): self.page.clicks += 1


class _Page:
    def __init__(self): self.clicks, self.attached = 0, None
    async def goto(self, url, timeout=0): pass
    async def wait_for_timeout(self, ms): pass
    async def evaluate(self, js):
        return [{"i": 0, "tag": "input", "type": "file", "required": True, "combo": False,
                 "name": "resume", "label": "Resume/CV"}]
    def locator(self, selector): return _Locator(self)
    def get_by_role(self, role, name=None): return _Locator(self)
    async def screenshot(self, path, full_page=False): open(path, "wb").close()
    async def inner_text(self, selector): return "Thank you for applying"


class _Job:
    id, source, source_id, company, url = 7, "lever", None, "Acme", "https://jobs.lever.co/acme/1"


@pytest.fixture
def filler(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    get_settings.cache_clear()
    monkeypatch.setattr(forms, "applicant_profile", lambda: {"name": "Ana Pérez", "email": "ana@mail.com"})
    yield lambda may_send: asyncio.run(forms.fill_form(_Page(), _Job(), str(tmp_path / "cv.pdf"), True, may_send))
    get_settings.cache_clear()


def test_complete_form_is_not_submitted_without_approval(filler) -> None:
    for may_send in (None, lambda plan: False):
        plan = filler(may_send)
        assert plan.awaiting_approval and not plan.sent


def test_complete_form_is_submitted_once_approved(filler) -> None:
    plan = filler(lambda plan: True)
    assert plan.sent and not plan.awaiting_approval
