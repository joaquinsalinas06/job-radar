"""Is everything actually working? Checks with a score, a live self-test and the market picture."""
import json
import shutil
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import httpx
import structlog
from sqlmodel import Session, col, select

from apps.api.config import get_settings
from apps.api.database import CVGeneration, Job
from services.apply.forms import applicant_profile, is_placeholder
from services.browser.session import PROFILE_DIR
from services.classify import kev
from services.cv.parser import get_all_bullets, parse_cv
from services.llm.claude import claude_available, read_status, run_skill
from services.llm.factory import get_embed_client
from services.matching.profile import load_profile
from services.normalization.skills import canonical_set

logger = structlog.get_logger(__name__)


def _file(name: str) -> Path:
    return Path(get_settings().data_dir) / name


def _read(name: str) -> dict:
    try:
        return json.loads(_file(name).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def _write(name: str, data: dict) -> None:
    _file(name).parent.mkdir(parents=True, exist_ok=True)
    _file(name).write_text(json.dumps(data, default=str, ensure_ascii=False), encoding="utf-8")


def record_run(results: list, warnings: list[str]) -> None:
    _write("last_run.json", {
        "finished_at": datetime.now(timezone.utc).isoformat(),
        "sources": [{"source": r.source, "new": r.count, "skipped": r.skipped,
                     "error": None if r.success else "; ".join(r.errors)[:300]} for r in results],
        "warnings": warnings,
    })


def _check(group: str, name: str, ok: bool, detail: str, fix: str = "", weight: int = 1) -> dict:
    return {"group": group, "name": name, "ok": ok, "detail": detail, "fix": "" if ok else fix, "weight": weight}


def score(checks: list[dict]) -> int:
    total = sum(c["weight"] for c in checks)
    return round(100 * sum(c["weight"] for c in checks if c["ok"]) / total) if total else 0


async def report(session: Session) -> dict:
    settings = get_settings()
    jobs = session.exec(select(Job)).all()
    claude = read_status()
    source = claude.get("api_key_source")
    embed_up = await get_embed_client().is_available()
    kev_up = await kev.is_available()

    def coverage(name: str, predicate, minimum: float, fix: str) -> dict:
        share = sum(1 for j in jobs if predicate(j)) / len(jobs) if jobs else 0.0
        return _check("Datos", name, share >= minimum, f"{share:.0%} de {len(jobs)} ofertas (meta {minimum:.0%})", fix, 2)

    try:
        profile_ok = not is_placeholder(applicant_profile())
        bullets = len(get_all_bullets(parse_cv(settings.knowledge_dir)))
    except Exception as exc:
        logger.error("quality.knowledge_failed", error=str(exc))
        profile_ok, bullets = False, 0

    checks = [
        _check("Motores", "Claude por suscripción", claude_available() and source in (None, "none"),
               "Sin API key: usa tu sesión de claude.ai" if source == "none" else "Aún sin verificar: corre la autoprueba",
               "Ejecuta `claude` e inicia sesión", 3),
        _check("Motores", "Kev (relevancia)", kev_up, "Responde" if kev_up else "Apagado", "./start.sh", 2),
        _check("Motores", "Ollama (similitud)", embed_up, "Responde" if embed_up else "Apagado", "ollama serve", 2),
        _check("Motores", "LaTeX (PDF)", bool(shutil.which(settings.latex_compiler)), settings.latex_compiler, "Instala MacTeX", 2),
        _check("Tú", "Perfil con tus datos", profile_ok, "Listo" if profile_ok else "Todavía son datos de ejemplo",
               "Ajustes → Perfil. Sin esto no se envía nada", 3),
        _check("Tú", "Logros para el CV", bullets >= 6, f"{bullets} logros", "Ajustes → Logros: agrega al menos 6", 2),
        _check("Tú", "Sesión en el navegador", PROFILE_DIR.exists(), "Perfil guardado" if PROFILE_DIR.exists() else "Sin perfil",
               "python scripts/browser_login.py"),
        _check("Fuentes", "Jooble", bool(settings.jooble_api_key), "Con clave" if settings.jooble_api_key else "Sin clave",
               "JOOBLE_API_KEY en .env (opcional)"),
        _check("Fuentes", "Reddit", bool(settings.reddit_client_id), "Con credenciales" if settings.reddit_client_id else "Sin credenciales",
               "REDDIT_CLIENT_ID/SECRET en .env (opcional)"),
        coverage("Ofertas con descripción", lambda j: len(j.description_clean or "") > 200, 0.9,
                 "Alguna fuente trae avisos vacíos o limitó las peticiones"),
        coverage("Clasificadas por Kev", lambda j: j.relevance_prob is not None, 0.95, "Busca de nuevo con Kev encendido"),
        coverage("Con puntaje", lambda j: j.match_score is not None, 0.95, "Busca de nuevo"),
    ]

    last = _read("last_run.json")
    for item in last.get("sources", []):
        if item["error"]:
            checks.append(_check("Fuentes", item["source"], False, item["error"], "Revisa el log de la API", 2))
    working = [i for i in last.get("sources", []) if not i["error"] and i["new"] + i["skipped"] > 0]
    checks.append(_check("Fuentes", "Última búsqueda", len(working) >= 4,
                         f"{len(working)} fuentes trajeron ofertas" if last else "Aún no has buscado", "Pulsa «Buscar ofertas»", 3))

    relevant = [j for j in jobs if not j.discard_reason]
    mine = canonical_set(load_profile().skills)
    demand = Counter(name for j in relevant for name in set(j.stack or []))
    histogram = Counter(min(9, int(j.match_score * 10)) for j in relevant if j.match_score is not None)
    cvs = [c.ats_score for c in session.exec(select(CVGeneration).where(col(CVGeneration.ats_score).is_not(None))).all()]
    return {
        "score": score(checks),
        "checks": checks,
        "claude": claude,
        "last_run": last,
        "stored": Counter(j.source for j in jobs),
        "selftest": _read("selftest.json"),
        "overview": {
            "total": len(jobs), "relevant": len(relevant), "discarded": len(jobs) - len(relevant),
            "tagged": sum(1 for j in jobs if j.insights),
            "cvs": len(cvs), "avg_ats": round(sum(cvs) / len(cvs), 3) if cvs else None,
            "histogram": [histogram.get(i, 0) for i in range(10)],
            "sources": Counter(j.source for j in relevant).most_common(),
            "modes": Counter(j.remote_type or "sin dato" for j in relevant).most_common(),
            "skills": [{"name": n, "count": c, "have": bool(canonical_set([n]) & mine)} for n, c in demand.most_common(14)],
        },
    }


async def selftest(only: str | None = None) -> dict:
    """Calls every engine for real. Each case reports pass/fail; nothing is mocked."""
    cases: list[dict] = []

    async def run(name: str, action) -> None:
        start = time.monotonic()
        try:
            ok, detail = await action()
        except Exception as exc:
            logger.error("selftest.case_failed", case=name, error=str(exc))
            ok, detail = False, str(exc)[:300]
        cases.append({"name": name, "ok": ok, "detail": detail, "seconds": round(time.monotonic() - start, 1)})

    async def claude_case():
        out = await run_skill("job-brief", {"job": {"title": "Backend Developer", "company": "Demo",
                              "description": "Requisitos: Python y SQL. Remoto."}},
                              {"type": "object", "properties": {"tags": {"type": "array", "items": {"type": "string"}}}, "required": ["tags"]})
        source = read_status().get("api_key_source")
        return bool(out["tags"]) and source in (None, "none"), f"Respondió con tu suscripción (apiKeySource={source})"

    async def kev_case():
        config = kev.load_classifier_config()
        context, threshold = kev.candidate_context(), 0.5
        hits = []
        async with httpx.AsyncClient(timeout=60.0) as client:
            for sample in config.get("selftest", []):
                job = Job(title=sample["title"], company="Demo", url="x", source="x", hash="x", description_clean=sample["text"])
                answer = await kev.classify(job, context, client, config)
                hits.append((answer["relevance"] >= threshold) == sample["relevant"])
        return sum(hits) >= len(hits) - 1, f"{sum(hits)}/{len(hits)} ofertas de ejemplo bien clasificadas"

    async def embed_case():
        vector = await get_embed_client().embed("desarrollador backend")
        return len(vector) == 768, f"Vector de {len(vector)} dimensiones"

    async def cv_case():
        from services.cv.tailor import build_cv

        job = Job(id=0, title="Backend Developer", company="Autoprueba", url="x", source="x", hash="x",
                  description_clean="Python, SQL, Docker", stack=["python", "sql", "docker"], ats_keywords=["python", "sql", "docker"])
        cv, ats, _ = await build_cv(job, use_llm=False)
        problems = "; ".join(ats.formatting_issues)
        return bool(cv.pdf_path) and not ats.formatting_issues, problems or "PDF compilado y legible por un ATS"

    available = {"claude": ("Claude (suscripción)", claude_case), "kev": ("Kev distingue tu carrera", kev_case),
                 "embed": ("Embeddings", embed_case), "cv": ("CV a PDF", cv_case)}
    for key, (name, action) in available.items():
        if only in (None, key):
            await run(name, action)
            cases[-1]["key"] = key
    previous = {c.get("key"): c for c in _read("selftest.json").get("cases", [])}
    merged = {**previous, **{c["key"]: c for c in cases}}
    cases = [merged[k] for k in available if k in merged]
    result = {"ran_at": datetime.now(timezone.utc).isoformat(), "cases": cases,
              "passed": sum(c["ok"] for c in cases), "total": len(cases)}
    _write("selftest.json", result)
    return result
