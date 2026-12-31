"""Approvals from the terminal.

  python scripts/approvals.py poll            read your replies once and send what you approved
  python scripts/approvals.py watch           the same every minute (Ctrl+C to stop)
  python scripts/approvals.py reply "A123 sí" test channel only: write a reply as if it came from you
"""
import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session  # noqa: E402

from apps.api.config import get_settings  # noqa: E402
from apps.api.database import create_db_and_tables, engine  # noqa: E402
from services.apply import proposals  # noqa: E402
from services.apply.approval import FileChannel  # noqa: E402
from services.apply.runner import send_approved  # noqa: E402


def poll_once() -> None:
    with Session(engine) as session:
        changed = proposals.poll(session)
        approved = [p.application_id for p in changed if p.status == "approved"]
        for p in changed:
            print(f"{p.code}: {p.status}")
    if approved:
        asyncio.run(send_approved(approved))


def main() -> None:
    create_db_and_tables()
    command = sys.argv[1] if len(sys.argv) > 1 else "poll"
    if command == "reply":
        channel = proposals.get_channel()
        if not isinstance(channel, FileChannel) or len(sys.argv) < 3:
            sys.exit("reply solo sirve con APPROVAL_CHANNEL=file: approvals.py reply \"A123 sí\"")
        channel.write_reply(sys.argv[2], get_settings().approval_owner)
        print("Respuesta escrita en", channel.inbox)
    elif command == "watch":
        while True:
            poll_once()
            time.sleep(60)
    else:
        poll_once()


if __name__ == "__main__":
    main()
