import re

from apps.api.database import Job


def skill_score(job: Job, profile_skills: set[str]) -> float:
    if not job.stack:
        return 0.0
    job_stack = {s.lower() for s in job.stack}
    if not job_stack:
        return 0.0
    profile_lower = {s.lower() for s in profile_skills}
    overlap = job_stack & profile_lower
    return len(overlap) / len(job_stack)


def detect_skill_gaps(job: Job, profile_skills: set[str]) -> list[str]:
    if not job.stack:
        return []
    profile_lower = {s.lower() for s in profile_skills}
    gaps = []
    for tech in job.stack:
        if tech.lower() not in profile_lower:
            gaps.append(tech)
    # Sort by mention frequency in description (proxy: length desc as tiebreaker)
    if job.description_clean:
        desc_lower = job.description_clean.lower()

        def _freq(t: str) -> int:
            return len(re.findall(re.escape(t.lower()), desc_lower))

        gaps.sort(key=_freq, reverse=True)
    return gaps
