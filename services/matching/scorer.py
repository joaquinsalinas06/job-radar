from dataclasses import dataclass

from apps.api.database import Job
from services.matching.profile import UserProfile
from services.matching.keyword import keyword_score
from services.matching.skill import skill_score, detect_skill_gaps
from services.matching.semantic import semantic_score

WEIGHTS: dict[str, float] = {
    "semantic": 0.35,
    "keyword": 0.25,
    "skill": 0.25,
    "seniority": 0.10,
    "preferences": 0.05,
}

_SENIORITY_LEVELS: dict[str, int] = {
    "intern": 0,
    "junior": 1,
    "mid": 2,
    "senior": 3,
    "lead": 4,
    "staff": 4,
    "principal": 5,
}


@dataclass
class MatchResult:
    job_id: int
    match_score: float
    semantic: float
    keyword: float
    skill: float
    seniority: float
    preferences: float
    skill_gaps: list[str]


def _seniority_score(job: Job, target: str) -> float:
    job_level = _SENIORITY_LEVELS.get(job.seniority or "", -1)
    tgt_level = _SENIORITY_LEVELS.get(target, 2)
    if job_level == -1:
        return 0.5  # unknown → neutral
    diff = abs(job_level - tgt_level)
    return {0: 1.0, 1: 0.7, 2: 0.4}.get(diff, 0.0)


def _preferences_score(job: Job, profile: UserProfile) -> float:
    scores = []

    # Remote type match
    if job.remote_type is None:
        scores.append(0.5)
    elif profile.target_remote == "any":
        scores.append(1.0)
    elif job.remote_type == profile.target_remote:
        scores.append(1.0)
    elif profile.target_remote == "remote" and job.remote_type == "hybrid":
        scores.append(0.4)
    else:
        scores.append(0.0)

    # Salary match
    if job.salary_min is not None and profile.target_salary_min > 0:
        ratio = job.salary_min / profile.target_salary_min
        salary_s = min(1.0, ratio)
        scores.append(salary_s)
    else:
        scores.append(0.5)

    return sum(scores) / len(scores)


async def score_job(
    job: Job,
    profile: UserProfile,
    conn,
) -> MatchResult:
    assert job.id is not None

    sem = await semantic_score(job, profile.embedding or [], conn)
    kw = keyword_score(job, profile.keywords)
    sk = skill_score(job, profile.skills)
    sen = _seniority_score(job, profile.target_seniority)
    pref = _preferences_score(job, profile)
    gaps = detect_skill_gaps(job, profile.skills)

    final = (
        WEIGHTS["semantic"] * sem
        + WEIGHTS["keyword"] * kw
        + WEIGHTS["skill"] * sk
        + WEIGHTS["seniority"] * sen
        + WEIGHTS["preferences"] * pref
    )
    final = max(0.0, min(1.0, final))

    return MatchResult(
        job_id=job.id,
        match_score=round(final, 4),
        semantic=round(sem, 4),
        keyword=round(kw, 4),
        skill=round(sk, 4),
        seniority=round(sen, 4),
        preferences=round(pref, 4),
        skill_gaps=gaps,
    )
