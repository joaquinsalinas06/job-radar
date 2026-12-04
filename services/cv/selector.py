from apps.api.database import Job
from services.cv.parser import CVBullet, CVSection
from services.matching.profile import UserProfile

_NEVER_FILTER_SECTIONS = {"education"}


def _bullet_score(bullet: CVBullet, job: Job) -> float:
    """Score a bullet based on keyword overlap with the job."""
    job_kws: set[str] = set()
    if job.ats_keywords:
        job_kws.update(k.lower() for k in job.ats_keywords)
    if job.stack:
        job_kws.update(s.lower() for s in job.stack)
    if job.title:
        job_kws.update(job.title.lower().split())

    if not bullet.keywords or not job_kws:
        return 0.0

    overlap = len(set(bullet.keywords) & job_kws)
    return overlap / max(len(bullet.keywords), 1)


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

    # Group bullets by section
    by_section: dict[str, list[CVBullet]] = defaultdict(list)
    for b in all_bullets:
        by_section[b.section].append(b)

    result: dict[str, list[CVBullet]] = {}

    for section_name, bullets in by_section.items():
        if section_name in _NEVER_FILTER_SECTIONS:
            # Education: keep all, original order
            result[section_name] = sorted(bullets, key=lambda b: b.original_index)
            continue

        # Score each bullet
        scored = [(b, _bullet_score(b, job)) for b in bullets]

        # Determine which to keep: top max_bullets_per_section by score
        scored_sorted = sorted(scored, key=lambda x: x[1], reverse=True)
        selected = [b for b, _ in scored_sorted[:max_bullets_per_section]]

        if not selected and bullets:
            # If nothing scored (no ats_keywords), keep top N in original order
            selected = bullets[:max_bullets_per_section]

        # Restore original order within company (sort by original_index)
        selected_sorted = sorted(selected, key=lambda b: b.original_index)
        result[section_name] = selected_sorted

    return result
