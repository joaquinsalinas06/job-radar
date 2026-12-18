from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from sqlmodel import Session, select, col

from apps.api.config import get_settings
from apps.api.database import Job, create_db_and_tables, engine
from apps.api.routers.batch import router as batch_router
from apps.api.routers.assistant import router as assistant_router
from apps.api.routers.cv import router as cv_router
from apps.api.routers.learning import router as learning_router
from apps.api.routers.matching import router as matching_router
from apps.api.routers.offers import router as offers_router
from apps.api.routers.pipeline import router as pipeline_router
from apps.api.routers.scheduler import router as scheduler_router
from apps.api.routers.settings import router as settings_router

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_log_level,
        structlog.dev.ConsoleRenderer(),
    ]
)

logger = structlog.get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("startup_begin")
    create_db_and_tables()
    logger.info("db_tables_ready")

    from services.scheduler.jobs import scheduler, setup_jobs

    if settings.scheduler_enabled:
        setup_jobs(settings.ingestion_cron, settings.embedding_cron)
        scheduler.start()
        logger.info("scheduler.started", jobs=[j.id for j in scheduler.get_jobs()])
    else:
        logger.info("scheduler.disabled — on-demand only")

    yield

    if settings.scheduler_enabled:
        scheduler.shutdown(wait=False)
        logger.info("scheduler.stopped")


app = FastAPI(title="Job Intelligence API", version="0.1.0", lifespan=lifespan)

app.include_router(pipeline_router)
app.include_router(matching_router)
app.include_router(offers_router)
app.include_router(cv_router)
app.include_router(scheduler_router)
app.include_router(settings_router)
app.include_router(learning_router)
app.include_router(batch_router)
app.include_router(assistant_router)

WEB_ORIGINS = [f"http://localhost:{port}" for port in range(3000, 3004)]


@app.middleware("http")
async def block_foreign_pages(request: Request, call_next):
    """No auth here, so any website open in the browser could drive the API. CORS only hides the answer."""
    origin = request.headers.get("origin")
    foreign = origin not in WEB_ORIGINS if origin else request.headers.get("sec-fetch-site") == "cross-site"
    if foreign:
        logger.warning("api.foreign_request_blocked", origin=origin, path=request.url.path)
        return Response(status_code=403)
    return await call_next(request)


# Stops DNS rebinding: a foreign domain pointed at 127.0.0.1 keeps its own Host header.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", "test"])
app.add_middleware(
    CORSMiddleware,
    allow_origins=WEB_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict:
    db_status = "ok"
    total_jobs = 0
    scored_jobs = 0
    applied_jobs = 0

    try:
        with Session(engine) as session:
            total_jobs = len(session.exec(select(Job)).all())
            scored_jobs = len(
                session.exec(select(Job).where(col(Job.match_score).is_not(None))).all()
            )
            applied_jobs = len(
                session.exec(select(Job).where(Job.status == "applied")).all()
            )
    except Exception:
        logger.error("health.db_failed")
        db_status = "error"

    from services.llm.factory import get_ai_client

    ai_client = get_ai_client()
    ai_status = "ok" if await ai_client.is_available() else "unavailable"

    from services.scheduler.jobs import get_scheduler_state

    from services.classify import kev
    from services.llm.factory import get_embed_client

    return {
        "status": "ok",
        "kev": "ok" if await kev.is_available() else "unavailable",
        "ollama": "ok" if await get_embed_client().is_available() else "unavailable",
        "db": db_status,
        "ai_provider": settings.ai_provider,
        "ai": ai_status,
        "scheduler": get_scheduler_state(),
        "stats": {
            "total_jobs": total_jobs,
            "scored_jobs": scored_jobs,
            "applied_jobs": applied_jobs,
        },
    }
