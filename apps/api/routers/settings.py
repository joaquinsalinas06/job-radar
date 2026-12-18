from pathlib import Path
from typing import Annotated, Any

import frontmatter
import structlog
import yaml
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session

from apps.api.config import get_settings
from apps.api.database import get_session
from services.knowledge.parser import parse_knowledge_base

logger = structlog.get_logger(__name__)
router = APIRouter(prefix="/api/settings", tags=["settings"])

SessionDep = Annotated[Session, Depends(get_session)]


# ─── Profile ─────────────────────────────────────────────────────────────────


class ProfileUpdate(BaseModel):
    name: str
    email: str
    phone: str = ""
    github: str
    linkedin: str | None = None
    location: str
    remote_pref: str = "Remote"
    target_seniority: str = "mid"
    target_remote: str = "remote"
    target_salary_min: int = 0
    preferred_roles: list[str] = []
    preferred_stack: list[str] = []


@router.get("/profile")
async def get_profile() -> dict:
    settings = get_settings()
    profile_path = Path(settings.knowledge_dir) / "profile.md"
    try:
        post = frontmatter.load(str(profile_path))
        return {"content": post.content, **post.metadata}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to load profile: {exc}")


@router.put("/profile")
async def update_profile(body: ProfileUpdate) -> dict:
    settings = get_settings()
    profile_path = Path(settings.knowledge_dir) / "profile.md"
    try:
        existing = frontmatter.load(str(profile_path))
        existing.metadata.update({
            "name": body.name,
            "email": body.email,
            "phone": body.phone,
            "github": body.github,
            "linkedin": body.linkedin,
            "location": body.location,
            "remote_pref": body.remote_pref,
            "target_seniority": body.target_seniority,
            "target_remote": body.target_remote,
            "target_salary_min": body.target_salary_min,
            "preferred_roles": body.preferred_roles,
            "preferred_stack": body.preferred_stack,
        })
        profile_path.write_text(frontmatter.dumps(existing), encoding="utf-8")
        logger.info("settings.profile_updated")
        return {"status": "ok"}
    except Exception as exc:
        logger.error("settings.profile_update_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ─── Knowledge ───────────────────────────────────────────────────────────────


@router.get("/knowledge")
async def list_knowledge() -> list[dict]:
    settings = get_settings()
    entries = parse_knowledge_base(Path(settings.knowledge_dir))
    result = []
    seen: set[str] = set()
    for e in entries:
        if e.source_file in seen:
            continue
        seen.add(e.source_file)
        first_line = e.content.strip().splitlines()[0] if e.content.strip() else ""
        title = first_line.lstrip("#").strip() or e.source_file
        result.append({
            "id": e.source_file,
            "type": e.chunk_type,
            "title": title,
            "source_file": e.source_file,
            "metadata": e.entry_metadata,
        })
    return result


def _knowledge_path(*parts: str) -> Path:
    """Resolve a user-supplied .md path, refusing anything outside the knowledge dir."""
    base = Path(get_settings().knowledge_dir).resolve()
    target = base.joinpath(*parts).resolve()
    if not target.is_relative_to(base) or target.suffix != ".md":
        raise HTTPException(status_code=422, detail="Invalid knowledge path")
    return target


class KnowledgeCreate(BaseModel):
    type: str
    filename: str
    content: str
    metadata: dict[str, Any] = {}


@router.post("/knowledge")
async def create_knowledge(body: KnowledgeCreate) -> dict:
    target_path = _knowledge_path(body.type, body.filename)
    target_path.parent.mkdir(parents=True, exist_ok=True)

    if target_path.exists():
        raise HTTPException(status_code=409, detail="File already exists")

    post = frontmatter.Post(body.content, **body.metadata)
    target_path.write_text(frontmatter.dumps(post), encoding="utf-8")
    logger.info("settings.knowledge_created", file=str(target_path))
    return {"status": "ok", "file": body.filename}


class KnowledgeUpdate(BaseModel):
    content: str
    metadata: dict[str, Any] = {}


@router.put("/knowledge/{entry_id:path}")
async def update_knowledge(entry_id: str, body: KnowledgeUpdate) -> dict:
    target_path = _knowledge_path(entry_id)
    if not target_path.exists():
        raise HTTPException(status_code=404, detail="Entry not found")

    post = frontmatter.Post(body.content, **body.metadata)
    target_path.write_text(frontmatter.dumps(post), encoding="utf-8")
    logger.info("settings.knowledge_updated", file=entry_id)
    return {"status": "ok"}


@router.delete("/knowledge/{entry_id:path}")
async def delete_knowledge(entry_id: str) -> dict:
    target_path = _knowledge_path(entry_id)
    if not target_path.exists():
        raise HTTPException(status_code=404, detail="Entry not found")
    target_path.unlink()
    logger.info("settings.knowledge_deleted", file=entry_id)
    return {"status": "ok"}


class FileBody(BaseModel):
    content: str


@router.get("/file/{entry_id:path}")
async def read_file(entry_id: str) -> dict:
    path = _knowledge_path(entry_id)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Entry not found")
    return {"content": path.read_text(encoding="utf-8")}


@router.put("/file/{entry_id:path}")
async def write_file(entry_id: str, body: FileBody) -> dict:
    """Create or replace a knowledge .md exactly as typed."""
    path = _knowledge_path(entry_id)
    try:
        frontmatter.loads(body.content)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Frontmatter inválido: {exc}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body.content, encoding="utf-8")
    logger.info("settings.knowledge_written", file=entry_id)
    return {"status": "ok"}


# ─── Sources ─────────────────────────────────────────────────────────────────

_SOURCES_PATH = Path(__file__).parent.parent.parent.parent / "config" / "sources.yaml"


@router.get("/sources")
async def get_sources() -> dict:
    try:
        with open(_SOURCES_PATH) as f:
            return yaml.safe_load(f) or {}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@router.put("/sources")
async def update_sources(body: dict) -> dict:
    try:
        with open(_SOURCES_PATH, "w") as f:
            yaml.dump(body, f, default_flow_style=False, allow_unicode=True)
        logger.info("settings.sources_updated")
        return {"status": "ok"}
    except Exception as exc:
        logger.error("settings.sources_update_failed", error=str(exc))
        raise HTTPException(status_code=500, detail=str(exc))


# ─── Preferences ─────────────────────────────────────────────────────────────

_ENV_PATH = Path(__file__).parent.parent.parent.parent / ".env"


class PreferencesUpdate(BaseModel):
    ai_provider: str
    scheduler_enabled: bool
    ingestion_cron: str = "0 8 * * *"
    embedding_cron: str = "30 8 * * *"


@router.get("/preferences")
async def get_preferences() -> dict:
    settings = get_settings()
    return {
        "ai_provider": settings.ai_provider,
        "scheduler_enabled": settings.scheduler_enabled,
        "ingestion_cron": settings.ingestion_cron,
        "embedding_cron": settings.embedding_cron,
    }


@router.put("/preferences")
async def update_preferences(body: PreferencesUpdate) -> dict:
    valid_providers = {"claude", "gemini", "openrouter", "groq", "ollama"}
    if body.ai_provider not in valid_providers:
        raise HTTPException(status_code=422, detail=f"Invalid provider. Valid: {valid_providers}")

    env_lines: list[str] = []
    try:
        if _ENV_PATH.exists():
            env_lines = _ENV_PATH.read_text(encoding="utf-8").splitlines()
    except Exception:
        pass

    updates = {
        "AI_PROVIDER": body.ai_provider,
        "SCHEDULER_ENABLED": str(body.scheduler_enabled).lower(),
        "INGESTION_CRON": body.ingestion_cron,
        "EMBEDDING_CRON": body.embedding_cron,
    }

    updated_keys: set[str] = set()
    new_lines: list[str] = []
    for line in env_lines:
        key = line.split("=")[0].strip() if "=" in line else ""
        if key in updates:
            new_lines.append(f"{key}={updates[key]}")
            updated_keys.add(key)
        else:
            new_lines.append(line)

    for key, val in updates.items():
        if key not in updated_keys:
            new_lines.append(f"{key}={val}")

    _ENV_PATH.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    logger.info("settings.preferences_updated", **updates)
    return {"status": "ok", "note": "Restart server to apply AI provider changes"}
