#!/usr/bin/env python3
"""Environment verification and setup script for Job Intelligence Platform."""

import asyncio
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def check(label: str, ok: bool) -> bool:
    icon = "✓" if ok else "✗"
    print(f"  {icon}  {label}")
    return ok


def ensure_dirs() -> bool:
    dirs = [
        PROJECT_ROOT / "data",
        PROJECT_ROOT / "data" / "generated_cvs",
        PROJECT_ROOT / "logs",
    ]
    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)
    return True


def check_python() -> bool:
    return sys.version_info >= (3, 12)


async def check_ollama(host: str) -> bool:
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{host}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def check_model(host: str, model: str) -> bool:
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{host}/api/tags")
            if r.status_code != 200:
                return False
            models = [m["name"] for m in r.json().get("models", [])]
            return any(model in m for m in models)
    except Exception:
        return False


def check_db() -> bool:
    try:
        from apps.api.database import create_db_and_tables
        create_db_and_tables()
        return True
    except Exception as e:
        print(f"     DB error: {e}")
        return False


async def main() -> None:
    from apps.api.config import get_settings
    settings = get_settings()

    print("\nJob Intelligence Platform — Setup Check")
    print("=" * 45)

    all_ok = True

    print("\n[Directories]")
    all_ok &= check("Created data/, logs/, data/generated_cvs/", ensure_dirs())

    print("\n[Python]")
    py_ok = check_python()
    all_ok &= check(f"Python 3.12+ (running {sys.version.split()[0]})", py_ok)

    print("\n[Ollama]")
    ollama_ok = await check_ollama(settings.ollama_host)
    all_ok &= check(f"Ollama running at {settings.ollama_host}", ollama_ok)

    if ollama_ok:
        embed_ok = await check_model(settings.ollama_host, settings.ollama_embed_model)
        chat_ok = await check_model(settings.ollama_host, settings.ollama_chat_model)
        check(f"Model {settings.ollama_embed_model}", embed_ok)
        check(f"Model {settings.ollama_chat_model}", chat_ok)
    else:
        check(f"Model {settings.ollama_embed_model} (skipped — Ollama unavailable)", False)
        check(f"Model {settings.ollama_chat_model} (skipped — Ollama unavailable)", False)

    print("\n[Database]")
    all_ok &= check("SQLite DB + tables created", check_db())

    print()
    if all_ok:
        print("All checks passed. Ready to run:")
        print("  uvicorn apps.api.main:app --reload")
    else:
        print("Some checks failed. Fix issues above before starting the server.")
        if not ollama_ok:
            print("\n  Hint: start Ollama with 'ollama serve'")
            print(f"  Then pull models: ollama pull {settings.ollama_embed_model}")
            print(f"                    ollama pull {settings.ollama_chat_model}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
