"""Exactly what was sent, kept per application in data/applications/<id>/, so you never apply blind."""
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

import structlog

from apps.api.config import get_settings

logger = structlog.get_logger(__name__)


def record_dir(application_id: int) -> Path:
    folder = Path(get_settings().data_dir) / "applications" / str(application_id)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def write_record(application_id: int, job, form_url: str | None, pdf_path: str, plan,
                 approval: dict | None = None) -> str:
    """Overwrites the snapshot with the latest attempt; screenshots are kept one per attempt."""
    folder = record_dir(application_id)
    now = datetime.now(timezone.utc)
    try:
        (folder / "job.json").write_text(json.dumps({
            "company": job.company, "title": job.title, "url": job.url, "form_url": form_url,
            "source": job.source, "description": job.description_clean or "", "saved_at": now.isoformat(),
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        shutil.copyfile(pdf_path, folder / "cv.pdf")
        (folder / "answers.json").write_text(json.dumps({
            "filled": plan.filled, "unknown": plan.unknown, "problem": plan.problem,
            "sent": plan.sent, "at": now.isoformat(), "approval": approval,
        }, ensure_ascii=False, indent=2), encoding="utf-8")
        if plan.screenshot and Path(plan.screenshot).exists():
            shutil.copyfile(plan.screenshot, folder / f"{now:%Y%m%dT%H%M%S}{'-sent' if plan.sent else ''}.png")
    except Exception as exc:
        logger.error("apply.record_failed", application_id=application_id, error=str(exc))
    return str(folder)
