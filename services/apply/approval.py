"""Your yes before each send: proposal codes, the fingerprint of what you approve, reading your
reply, and the channel that carries both. Pure logic, no database (see proposals.py).

The channel is deliberately small: send a text, fetch replies. The "file" channel is the test one;
a WhatsApp channel (Hayloft) only has to implement the same two methods once it has a real API.
"""
import hashlib
import json
import re
import secrets
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import structlog

logger = structlog.get_logger(__name__)

_LETTERS = "ACDEFHJKMNPRTUVWXY"  # no B/8, O/0, I/1, S/5, G/6, L, Q, Z/2 look-alikes
_YES = {"si", "s", "ok", "dale", "yes", "y", "envia", "enviala", "aprobado", "aprobada"}
_NO = {"no", "n", "nop", "cancela", "descarta", "no envies", "no la envies"}
_REPLY = re.compile(r"^\s*([a-z]\d{3})\b[\s,.:;!-]*(.*)$", re.S)


def new_code() -> str:
    return secrets.choice(_LETTERS) + f"{secrets.randbelow(1000):03d}"


def file_sha256(path: str) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def fingerprint(job_id: int, cv_sha256: str, filled: dict[str, str]) -> str:
    """What your yes covers: this job, this exact CV, these exact answers. Change any and it's a new question."""
    payload = json.dumps({"job": job_id, "cv": cv_sha256, "answers": filled}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def _plain(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in text if not unicodedata.combining(c))


@dataclass
class Verdict:
    code: str
    decision: str  # approved | rejected | changes
    note: str = ""


def parse_reply(text: str) -> Verdict | None:
    """'A123 sí' approves, 'A123 no' rejects, 'A123 <anything else>' asks for a change.
    Without a code nothing is decided: a loose "sí" never approves the wrong application."""
    match = _REPLY.match(_plain(text))
    if not match:
        return None
    code, rest = match.group(1).upper(), match.group(2).strip()
    words = " ".join(re.sub(r"[^\w\s]", " ", rest).split())
    if not words:
        return None
    if words in _YES:
        return Verdict(code, "approved")
    if words in _NO:
        return Verdict(code, "rejected")
    original = re.sub(r"^\s*\S+[\s,.:;!-]*", "", text, count=1).strip()  # keep your accents and case
    return Verdict(code, "changes", original)


def proposal_text(code: str, summary: dict, expires_at: datetime) -> str:
    lines = [f"[{code}] {summary.get('title', '')} · {summary.get('company', '')}"]
    if summary.get("form_url"):
        lines.append(summary["form_url"])
    if summary.get("cv"):
        lines.append(f"CV: {summary['cv']}")
    for question, answer in (summary.get("answers") or {}).items():
        lines.append(f"- {question[:80]}: {str(answer)[:200]}")
    for question, answer in (summary.get("open_answers") or {}).items():
        lines += ["", f"Me pidieron: {question}", f"Escribí: {answer}"]
    lines += ["", f"Responde «{code} sí» para enviar, «{code} no» para descartar, o «{code}» y lo que cambiarías.",
              f"Vence el {expires_at.astimezone():%d/%m a las %H:%M}."]
    return "\n".join(lines)


@dataclass
class Reply:
    sender: str
    text: str
    received_at: datetime


class Channel(Protocol):
    name: str

    def send(self, code: str, text: str) -> None: ...

    def replies(self) -> list[Reply]: ...


class FileChannel:
    """Test channel: proposals go to outbox.jsonl, replies are read from inbox.jsonl.
    Write a reply with: python scripts/approvals.py reply "A123 sí"."""
    name = "file"

    def __init__(self, folder: Path, owner: str) -> None:
        self.folder, self.owner = folder, owner
        folder.mkdir(parents=True, exist_ok=True)
        self.outbox, self.inbox, self.cursor = folder / "outbox.jsonl", folder / "inbox.jsonl", folder / "inbox.cursor"

    def send(self, code: str, text: str) -> None:
        record = {"to": self.owner, "code": code, "text": text, "sent_at": datetime.now(timezone.utc).isoformat()}
        with self.outbox.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        logger.info("approval.sent", channel=self.name, code=code)

    def write_reply(self, text: str, sender: str | None = None) -> None:
        record = {"from": sender or self.owner, "text": text, "received_at": datetime.now(timezone.utc).isoformat()}
        with self.inbox.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def replies(self) -> list[Reply]:
        """Only what arrived since the last read."""
        if not self.inbox.exists():
            return []
        start = int(self.cursor.read_text() or 0) if self.cursor.exists() else 0
        with self.inbox.open("rb") as f:
            f.seek(start)
            chunk = f.read()
        # Only whole lines: a reply still being written is read next time.
        complete = chunk[: chunk.rfind(b"\n") + 1]
        found: list[Reply] = []
        for line in complete.decode("utf-8").splitlines():
            try:
                item = json.loads(line)
                found.append(Reply(str(item["from"]), str(item["text"]), datetime.fromisoformat(item["received_at"])))
            except Exception as exc:
                logger.error("approval.bad_reply_line", error=str(exc))
        self.cursor.write_text(str(start + len(complete)))
        return found
