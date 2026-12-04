import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import structlog
import yaml
from sqlmodel import Session

from apps.api.database import engine
from services.ingestion.base import BaseIngester, IngestResult
from services.ingestion.greenhouse import GreenhouseIngester
from services.ingestion.lever import LeverIngester
from services.ingestion.remoteok import RemoteOKIngester
from services.ingestion.remotive import RemotiveIngester

logger = structlog.get_logger(__name__)

_CONFIG_PATH = Path(__file__).parent.parent.parent / "config" / "sources.yaml"
_INGESTER_TIMEOUT = 60.0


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


def _build_ingesters(config: dict, sources: Optional[list[str]] = None) -> list[BaseIngester]:
    ingesters: list[BaseIngester] = []

    if sources is None or "remoteok" in sources:
        if config.get("remoteok", {}).get("enabled"):
            tags = config["remoteok"].get("tags")
            ingesters.append(RemoteOKIngester(tags=tags))

    if sources is None or "remotive" in sources:
        if config.get("remotive", {}).get("enabled"):
            cat = config["remotive"].get("category", "software-dev")
            ingesters.append(RemotiveIngester(category=cat))

    if sources is None or "greenhouse" in sources:
        companies = config.get("greenhouse", {}).get("companies", [])
        if companies:
            ingesters.append(GreenhouseIngester(companies=companies))

    if sources is None or "lever" in sources:
        companies = config.get("lever", {}).get("companies", [])
        if companies:
            ingesters.append(LeverIngester(companies=companies))

    return ingesters


async def _run_ingester_isolated(ingester: BaseIngester, dry_run: bool = False) -> IngestResult:
    with Session(engine) as session:
        return await ingester.ingest(session, dry_run=dry_run)


async def run_pipeline(sources: Optional[list[str]] = None, dry_run: bool = False) -> PipelineResult:
    config = _load_config()
    ingesters = _build_ingesters(config, sources)
    pipeline_result = PipelineResult()

    if not ingesters:
        logger.warning("pipeline.no_ingesters", sources=sources)
        return pipeline_result

    logger.info("pipeline.start", ingesters=[i.name for i in ingesters])

    tasks = [asyncio.wait_for(_run_ingester_isolated(ing, dry_run=dry_run), timeout=_INGESTER_TIMEOUT) for ing in ingesters]
    raw_results = await asyncio.gather(*tasks, return_exceptions=True)

    for ingester, result in zip(ingesters, raw_results):
        if isinstance(result, Exception):
            logger.error("pipeline.ingester_failed", source=ingester.name, error=str(result))
            pipeline_result.results.append(
                IngestResult(source=ingester.name, success=False, errors=[str(result)])
            )
        else:
            pipeline_result.results.append(result)

    logger.info(
        "pipeline.complete",
        inserted=pipeline_result.total_inserted,
        skipped=pipeline_result.total_skipped,
        errors=pipeline_result.total_errors,
    )
    return pipeline_result
