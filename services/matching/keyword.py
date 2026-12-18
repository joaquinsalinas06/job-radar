from apps.api.database import Job
from services.normalization.skills import canonical_set


def keyword_score(job: Job, profile_keywords: set[str]) -> float:
    if not job.ats_keywords:
        return 0.0
    job_kws = canonical_set(job.ats_keywords)
    if not job_kws:
        return 0.0
    overlap = job_kws & canonical_set(profile_keywords)
    return len(overlap) / len(job_kws)
