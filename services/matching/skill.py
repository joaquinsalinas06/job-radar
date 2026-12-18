import re

from apps.api.database import Job
from services.normalization.skills import canonical, canonical_set


def skill_score(job: Job, profile_skills: set[str]) -> float:
    if not job.stack:
        return 0.0
    job_stack = canonical_set(job.stack)
    if not job_stack:
        return 0.0
    overlap = job_stack & canonical_set(profile_skills)
    return len(overlap) / len(job_stack)


def detect_skill_gaps(job: Job, profile_skills: set[str]) -> list[str]:
    if not job.stack:
        return []
    mine = canonical_set(profile_skills)
    gaps = []
    for tech in job.stack:
        if canonical(tech) not in mine:
            gaps.append(tech)
    # Sort by mention frequency in description (proxy: length desc as tiebreaker)
    if job.description_clean:
        desc_lower = job.description_clean.lower()

        def _freq(t: str) -> int:
            return len(re.findall(re.escape(t.lower()), desc_lower))

        gaps.sort(key=_freq, reverse=True)
    return gaps
