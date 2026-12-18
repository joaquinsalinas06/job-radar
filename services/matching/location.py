"""Can you actually take this job from where you live? ok | doubt | no, with the reason."""
import re

from apps.api.database import Job
from services.ranking_config import RankingConfig

_GENERIC = re.compile(r"^\W*(fully )?(remote|remoto|distributed|home office)?\W*$", re.I)


def _mentions(text: str, terms: list[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(term.lower())}(?!\w)", text) for term in terms)


def location_fit(job: Job, cfg: RankingConfig) -> tuple[str, str]:
    place = (job.location or "").strip()
    low = place.lower()
    if not cfg.allowed_locations or job.source in cfg.local_sources or _mentions(low, cfg.allowed_locations):
        return "ok", ""
    mode = job.remote_type
    if mode == "remote":
        if _mentions(low, cfg.remote_restrictions):
            return "doubt", f"Remoto, pero el aviso dice {place}: confirma que aceptan desde tu país"
        return "ok", ""
    if _GENERIC.match(place):
        return "ok", ""
    if mode == "hybrid":
        return "doubt", f"Híbrido en {place}: tendrías que estar allí algunos días"
    if mode == "onsite":
        return "no", f"Presencial en {place}"
    return "doubt", f"En {place} y no dice si es remoto"


def location_score(job: Job, cfg: RankingConfig) -> tuple[float, str]:
    """Home first, then remote jobs open to your region, then remote that does not say."""
    low = (job.location or "").lower()
    verdict, note = location_fit(job, cfg)
    if job.source in cfg.local_sources or _mentions(low, cfg.home_locations):
        return cfg.location_scores["home"], f"En tu país ({job.location or job.source})"
    if verdict != "ok":
        return cfg.location_scores["doubt"], note
    if _mentions(low, cfg.allowed_locations):
        return cfg.location_scores["region"], f"Abierta a tu región ({job.location})"
    return cfg.location_scores["remote"], "Remoto, sin decir desde qué países"
