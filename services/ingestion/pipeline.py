import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import AsyncGenerator, Callable, Optional

import structlog
import yaml
from sqlmodel import Session

from apps.api.database import engine
from services.browser.session import Attention, needs_you
from services.ingestion.base import BaseIngester, IngestResult
from services.ingestion.greenhouse import GreenhouseIngester
from services.ingestion.lever import LeverIngester
from services.ingestion.remoteok import RemoteOKIngester
from services.ingestion.remotive import RemotiveIngester
from services.ingestion.boards import (
    AshbyIngester,
    ComputrabajoIngester,
    GetOnBoardIngester,
    JoobleIngester,
    RedditIngester,
    SuccessFactorsIngester,
    WeWorkRemotelyIngester,
    WorkdayIngester,
)
from services.ingestion.bumeran import BumeranIngester
from services.ingestion.informal import InformalIngester
from services.ingestion.jobspy_source import JobSpyIngester
from services.ingestion.linkedin_session import LinkedInSessionIngester
from services.ranking_config import load_ranking

logger = structlog.get_logger(__name__)

_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "sources.yaml"


@dataclass
class PipelineResult:
    results: list[IngestResult] = field(default_factory=list)

    @property
    def total_inserted(self) -> int:
        return sum(r.count for r in self.results)

    @property
    def total_skipped(self) -> int:
        return sum(r.skipped for r in self.results)

    @property
    def total_errors(self) -> int:
        return sum(len(r.errors) for r in self.results)

    def to_dict(self) -> dict:
        return {
            "total_inserted": self.total_inserted,
            "total_skipped": self.total_skipped,
            "total_errors": self.total_errors,
            "sources": [
                {
                    "source": r.source,
                    "success": r.success,
                    "count": r.count,
                    "skipped": r.skipped,
                    "errors": r.errors,
                }
                for r in self.results
            ],
        }


def _load_config() -> dict:
    with open(_CONFIG_PATH) as f:
        return yaml.safe_load(f)


# section name in sources.yaml -> factory(section, whole config)
_FACTORIES: dict[str, Callable[[dict, dict], BaseIngester]] = {
    "remoteok": lambda c, _: RemoteOKIngester(tags=c.get("tags")),
    "remotive": lambda c, _: RemotiveIngester(category=c.get("category", "software-dev")),
    "greenhouse": lambda c, _: GreenhouseIngester(companies=c["companies"]),
    "lever": lambda c, _: LeverIngester(companies=c["companies"]),
    "ashby": lambda c, _: AshbyIngester(companies=c["companies"]),
    "weworkremotely": lambda c, _: WeWorkRemotelyIngester(),
    "getonbrd": lambda c, cfg: GetOnBoardIngester(queries=cfg["search"]["terms"]),
    "successfactors": lambda c, _: SuccessFactorsIngester(sites=c["sites"]),
    "workday": lambda c, cfg: WorkdayIngester(sites=c["sites"], search=cfg["search"]["location"]),
    "computrabajo": lambda c, cfg: ComputrabajoIngester(queries=cfg["search"]["terms"], pages_per_term=c.get("pages_per_term", 5),
                                                    max_details=c.get("max_details", 800)),
    "bumeran": lambda c, cfg: BumeranIngester(queries=cfg["search"]["terms"], pages_per_term=c.get("pages_per_term", 3)),
    "indeed": lambda c, cfg: JobSpyIngester("indeed", cfg["search"], c.get("results_per_term", 25)),
    "linkedin": lambda c, cfg: LinkedInSessionIngester(
        cfg["search"]["terms"], c.get("pages_per_term", 2), c.get("max_details", 150), c.get("posts") or [],
    ) if c.get("session") else JobSpyIngester("linkedin", cfg["search"], c.get("results_per_term", 15)),
    "jooble": lambda c, cfg: JoobleIngester(queries=cfg["search"]["terms"], location=cfg["search"]["location"]),
    "reddit": lambda c, _: RedditIngester(subreddits=c["subreddits"]),
    "informal": lambda c, _: InformalIngester(queries=c["queries"]),
}


def _build_ingesters(config: dict, sources: Optional[list[str]] = None) -> list[BaseIngester]:
    ingesters: list[BaseIngester] = []
    for name, factory in _FACTORIES.items():
        section = config.get(name)
        if section is None or section.get("enabled") is False:
            continue
        if sources is not None and name not in sources:
            continue
        if any(not section[key] for key in ("companies", "sites") if key in section):
            continue
        try:
            ingesters.append(factory(section, config))
        except Exception as exc:
            logger.error("pipeline.bad_source_config", source=name, error=repr(exc))
    return ingesters


async def _run_ingester_isolated(ingester: BaseIngester, dry_run: bool = False) -> IngestResult:
    with Session(engine) as session:
        return await ingester.ingest(session, dry_run=dry_run)


async def _run_with_timeout(ingester: BaseIngester, dry_run: bool, gate: asyncio.Semaphore) -> IngestResult:
    """Never raises: one broken source must not stop the others."""
    try:
        async with gate:
            result = await asyncio.wait_for(
                _run_ingester_isolated(ingester, dry_run=dry_run),
                timeout=getattr(ingester, "timeout", 90.0),
            )
    except Exception as exc:
        error = str(exc) or type(exc).__name__  # TimeoutError has an empty message
        logger.error("pipeline.ingester_failed", source=ingester.name, error=error)
        return IngestResult(source=ingester.name, success=False, errors=[error])
    if result.errors:
        logger.error("pipeline.ingester_errors", source=result.source, errors=result.errors[:5])
    return result


# Sources that search by words, so a request like "practicante de datos" makes sense for them.
TERM_SOURCES = ("computrabajo", "bumeran", "indeed", "linkedin", "getonbrd", "jooble")


def with_terms(config: dict, terms: list[str]) -> dict:
    """The same sources.yaml, searching for something specific this one time."""
    linkedin = {**(config.get("linkedin") or {}), "posts": [f'"estamos buscando" {term}' for term in terms]}
    return {**config, "search": {**config["search"], "terms": terms}, "linkedin": linkedin}


async def iter_pipeline(
    sources: Optional[list[str]] = None, dry_run: bool = False, terms: Optional[list[str]] = None
) -> AsyncGenerator[IngestResult | BaseIngester, None]:
    """The only ingestion path. Sources run in parallel.

    Yields each ingester when it is launched, then each IngestResult as it finishes, and an Attention
    when a source needs the user (and again when it no longer does).
    """
    config = _load_config()
    if terms:
        config, sources = with_terms(config, terms), sources or list(TERM_SOURCES)
    ingesters = _build_ingesters(config, sources)
    if not ingesters:
        logger.warning("pipeline.no_ingesters", sources=sources)
        return

    logger.info("pipeline.start", ingesters=[i.name for i in ingesters])
    gate = asyncio.Semaphore(load_ranking().concurrency.get("sources", 6))
    tasks = [asyncio.create_task(_run_with_timeout(i, dry_run, gate)) for i in ingesters]
    try:
        for ingester in ingesters:
            yield ingester
        pending, told = set(tasks), None
        while pending:
            done, pending = await asyncio.wait(pending, timeout=2, return_when=asyncio.FIRST_COMPLETED)
            if needs_you.message != told:
                told = needs_you.message
                yield Attention(told)
            for task in done:
                yield task.result()
    finally:
        for task in tasks:
            task.cancel()  # no-op when finished; stops work if the consumer leaves


async def run_pipeline(sources: Optional[list[str]] = None, dry_run: bool = False) -> PipelineResult:
    pipeline_result = PipelineResult()
    async for item in iter_pipeline(sources, dry_run):
        if isinstance(item, IngestResult):
            pipeline_result.results.append(item)

    logger.info(
        "pipeline.complete",
        inserted=pipeline_result.total_inserted,
        skipped=pipeline_result.total_skipped,
        errors=pipeline_result.total_errors,
    )
    return pipeline_result
