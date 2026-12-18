from apps.api.database import Job
from services.cv.parser import CVBullet, CVSection
from services.matching.profile import UserProfile
from services.normalization.skills import canonical

_NEVER_FILTER_SECTIONS = {"education"}


def _bullet_score(bullet: CVBullet, job: Job) -> float:
    """Score a bullet based on keyword overlap with the job."""
    job_kws: set[str] = set()
    if job.ats_keywords:
        job_kws.update(canonical(k) for k in job.ats_keywords)
    if job.stack:
        job_kws.update(canonical(s) for s in job.stack)
    if job.title:
        job_kws.update(job.title.lower().split())

    if not bullet.keywords or not job_kws:
        return 0.0

    overlap = len(set(bullet.keywords) & job_kws)
    return overlap / max(len(bullet.keywords), 1)


def room_for(bullet: CVBullet, max_per_section: int) -> tuple[str, str | None, int]:
    """Which quota a bullet counts against: each employer has its own; projects share a smaller one."""
    if bullet.section == "experience":
        return bullet.section, bullet.source, max_per_section
    return bullet.section, None, max_per_section - 1


def select_bullets(
    job: Job,
    all_bullets: list[CVBullet],
    profile: UserProfile,
    max_bullets_per_section: int = 4,
) -> dict[str, list[CVBullet]]:
    """Select and reorder bullets by relevance to job.

    Rules:
    - Education section: always include all bullets unchanged.
    - All other sections: score by keyword overlap, keep top N.
    - Within a company/section: preserve original chronological order.
    - Never modify bullet text.
    """
    from collections import defaultdict

    groups: dict[tuple, list[CVBullet]] = defaultdict(list)
    for b in all_bullets:
        section, source, _ = room_for(b, max_bullets_per_section)
        groups[(section, source)].append(b)

    result: dict[str, list[CVBullet]] = {}

    for (section_name, _), bullets in groups.items():
        if section_name in _NEVER_FILTER_SECTIONS:
            # Education: keep all, original order
            result[section_name] = sorted(bullets, key=lambda b: b.original_index)
            continue

        limit = room_for(bullets[0], max_bullets_per_section)[2]
        # Highest keyword overlap first; ties keep the order you wrote them in.
        best = sorted(bullets, key=lambda b: _bullet_score(b, job), reverse=True)[:limit]
        result.setdefault(section_name, []).extend(sorted(best, key=lambda b: b.original_index))

    return result
