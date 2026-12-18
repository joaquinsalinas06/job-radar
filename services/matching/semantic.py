import math
from typing import Optional

import structlog

from apps.api.database import Job
from services.embeddings.store import get_job_embedding

logger = structlog.get_logger(__name__)


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        raise ValueError(f"Vector dimension mismatch: {len(a)} vs {len(b)}")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


async def semantic_score(
    job: Job,
    profile_embedding: list[float],
    conn,
    floor: float = 0.5,
) -> float:
    if job.id is None or not profile_embedding:  # Ollama off: score without similarity, don't fail
        return 0.0

    job_embedding = get_job_embedding(job.id, conn)
    if job_embedding is None:
        logger.debug("semantic_score.no_embedding", job_id=job.id)
        return 0.0

    score = cosine_similarity(job_embedding, profile_embedding)
    # Cosine similarity for embeddings tends to be in [0.5, 1.0] range.
    # Rescale from the floor in config/ranking.yaml to [0, 1]
    rescaled = max(0.0, min(1.0, (score - floor) / (1.0 - floor)))
    return rescaled
