"""Loads config/ranking.yaml, plus the overrides learned in knowledge/memoria.md."""
import re
from pathlib import Path
from typing import Optional

import structlog
import yaml
from pydantic import BaseModel, Field, model_validator

from apps.api.config import get_settings

logger = structlog.get_logger(__name__)

RANKING_PATH = Path(__file__).parent.parent / "config" / "ranking.yaml"
_OVERRIDES_BLOCK = re.compile(r"```yaml\s*\n(.*?)```", re.S)


class RankingConfig(BaseModel):
    weights: dict[str, float]
    relevance_threshold: float = Field(ge=0, le=1)
    min_score_to_show: float = Field(ge=0, le=1)
    seniority_levels: dict[str, int]
    seniority_distance_scores: list[float]
    unknown_value: float = Field(ge=0, le=1)
    hybrid_when_remote_wanted: float = Field(ge=0, le=1)
    semantic_floor: float = Field(ge=0, lt=1)
    concurrency: dict[str, int]
    top_n_for_claude_review: int = Field(ge=0)
    nice_to_have_weight: float = Field(ge=0, le=1)
    top_n_for_claude_brief: int = Field(default=10, ge=0)
    claude_model: str = "sonnet"
    batch_model: str = "haiku"
    batch_size: int = Field(default=6, ge=1, le=20)
    allowed_locations: list[str] = []
    remote_restrictions: list[str] = []
    local_sources: list[str] = []
    doubtful_location_factor: float = Field(default=1.0, ge=0, le=1)
    home_locations: list[str] = []
    location_scores: dict[str, float] = {"home": 1.0, "region": 0.75, "remote": 0.45, "doubt": 0.1}
    evidence_prior: float = Field(default=0, ge=0)

    @model_validator(mode="after")
    def _weights_sum_to_one(self) -> "RankingConfig":
        expected = {"semantic", "keyword", "skill", "location", "seniority", "preferences"}
        if set(self.weights) != expected:
            raise ValueError(f"weights must be exactly {sorted(expected)}")
        if abs(sum(self.weights.values()) - 1.0) > 0.001:
            raise ValueError(f"weights must sum to 1.0, got {sum(self.weights.values()):.3f}")
        return self


def memory_overrides(knowledge_dir: Optional[str] = None) -> dict:
    path = Path(knowledge_dir or get_settings().knowledge_dir) / "memoria.md"
    if not path.exists():
        return {}
    match = _OVERRIDES_BLOCK.search(path.read_text(encoding="utf-8"))
    if not match:
        return {}
    try:
        return yaml.safe_load(match.group(1)) or {}
    except yaml.YAMLError as exc:
        logger.error("ranking.memory_overrides_invalid", error=str(exc))
        return {}


def load_ranking(knowledge_dir: Optional[str] = None) -> RankingConfig:
    base = yaml.safe_load(RANKING_PATH.read_text(encoding="utf-8"))
    overrides = memory_overrides(knowledge_dir)
    merged = dict(base)
    for key, value in overrides.items():
        if key == "weights" and isinstance(value, dict):
            weights = {**base["weights"], **{k: v for k, v in value.items() if k in base["weights"]}}
            total = sum(weights.values())
            merged["weights"] = {k: v / total for k, v in weights.items()} if total > 0 else base["weights"]
        elif key in base:
            merged[key] = value
    try:
        return RankingConfig(**merged)
    except ValueError as exc:
        if not overrides:
            raise
        logger.error("ranking.memory_overrides_rejected", error=str(exc))
        return RankingConfig(**base)
