from dataclasses import dataclass, field
from typing import Optional

from apps.api.database import Job
from services.matching.keyword import keyword_score
from services.matching.location import location_score
from services.matching.profile import UserProfile
from services.matching.semantic import semantic_score
from services.matching.skill import detect_skill_gaps, skill_score
from services.ranking_config import RankingConfig, load_ranking


@dataclass
class MatchResult:
    job_id: int
    match_score: float
    semantic: float
    keyword: float
    skill: float
    location: float
    seniority: float
    preferences: float
    skill_gaps: list[str]
    weights: dict[str, float] = field(default_factory=dict)
    why: dict[str, str] = field(default_factory=dict)


def _seniority_score(job: Job, target: str, cfg: Optional[RankingConfig] = None) -> float:
    cfg = cfg or load_ranking()
    job_level = cfg.seniority_levels.get(job.seniority or "")
    if job_level is None:
        return cfg.unknown_value
    diff = abs(job_level - cfg.seniority_levels.get(target, job_level))
    scores = cfg.seniority_distance_scores
    return scores[diff] if diff < len(scores) else 0.0


def _preferences_score(job: Job, profile: UserProfile, cfg: Optional[RankingConfig] = None) -> float:
    cfg = cfg or load_ranking()

    if job.remote_type is None:
        remote = cfg.unknown_value
    elif profile.target_remote == "any" or job.remote_type == profile.target_remote:
        remote = 1.0
    elif profile.target_remote == "remote" and job.remote_type == "hybrid":
        remote = cfg.hybrid_when_remote_wanted
    else:
        remote = 0.0

    if job.salary_monthly is not None and profile.target_salary_min > 0:
        salary = min(1.0, job.salary_monthly / profile.target_salary_min)
    else:
        salary = cfg.unknown_value

    return (remote + salary) / 2


def _tempered(ratio: float, evidence: int, cfg: RankingConfig) -> float:
    """Pull ratios built on little evidence towards "unknown"."""
    if not evidence:
        return ratio
    return (ratio * evidence + cfg.unknown_value * cfg.evidence_prior) / (evidence + cfg.evidence_prior)


async def score_job(
    job: Job,
    profile: UserProfile,
    conn,
    cfg: Optional[RankingConfig] = None,
) -> MatchResult:
    assert job.id is not None
    cfg = cfg or load_ranking()

    parts = {
        "semantic": await semantic_score(job, profile.embedding or [], conn, cfg.semantic_floor),
        "keyword": _tempered(keyword_score(job, profile.keywords), len(job.ats_keywords or []), cfg),
        "skill": _tempered(skill_score(job, profile.skills), len(job.stack or []), cfg),
        "location": location_score(job, cfg)[0],
        "seniority": _seniority_score(job, profile.target_seniority, cfg),
        "preferences": _preferences_score(job, profile, cfg),
    }
    gaps = detect_skill_gaps(job, profile.skills)
    final = max(0.0, min(1.0, sum(cfg.weights[k] * v for k, v in parts.items())))

    stack = job.stack or []
    why = {
        "semantic": "Parecido entre la oferta y tu perfil" if profile.embedding else "Sin embeddings (¿Ollama apagado?)",
        "keyword": f"{round(keyword_score(job, profile.keywords) * 100)}% de sus {len(job.ats_keywords or [])} keywords están en tu knowledge" if job.ats_keywords else "La oferta no tiene keywords detectadas",
        "skill": (f"Tienes {len(stack) - len(gaps)} de {len(stack)} tecnologías" + (f"; te faltan: {', '.join(gaps[:5])}" if gaps else "")) if stack else "La oferta no nombra tecnologías",
        "location": location_score(job, cfg)[1],
        "seniority": f"Pide {job.seniority or 'nivel no indicado'}; buscas {profile.target_seniority}",
        "preferences": f"Modalidad {job.remote_type or 'no indicada'}; prefieres {profile.target_remote}",
    }

    return MatchResult(
        job_id=job.id,
        match_score=round(final, 4),
        skill_gaps=gaps,
        weights=dict(cfg.weights),
        why=why,
        **{k: round(v, 4) for k, v in parts.items()},
    )


def apply_result(job: Job, result: MatchResult) -> None:
    job.match_score = result.match_score
    job.semantic_score = result.semantic
    job.keyword_score = result.keyword
    job.skill_score = result.skill
    job.seniority_score = result.seniority
    job.preferences_score = result.preferences
    job.score_breakdown = {
        **{k: getattr(result, k) for k in result.weights},
        "weights": result.weights,
        "why": result.why,
    }
    job.skill_gaps = result.skill_gaps
