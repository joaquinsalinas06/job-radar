import math
from typing import Optional

import structlog

from apps.api.database import Job, KnowledgeEntry
from services.embeddings.chunker import chunk_text
from services.llm.base import AIClient
from services.llm.factory import get_embed_client

logger = structlog.get_logger(__name__)

_MAX_TOKENS = 512


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(x * x for x in vector))
    if norm == 0:
        return vector
    return [x / norm for x in vector]


def _truncate_text(text: str, max_tokens: int = _MAX_TOKENS) -> str:
    approx_chars = max_tokens * 4
    return text[:approx_chars]


async def embed_text(text: str, client: Optional[AIClient] = None) -> list[float]:
    c = client or get_embed_client()
    embedding = await c.embed(_truncate_text(text))
    return _normalize(embedding)


async def embed_job(job: Job, client: Optional[AIClient] = None) -> list[float]:
    parts = [job.title, job.company]
    if job.description_clean:
        parts.append(_truncate_text(job.description_clean))
    text = " | ".join(p for p in parts if p)
    return await embed_text(text, client)


async def embed_knowledge_entry(
    entry: KnowledgeEntry,
    client: Optional[AIClient] = None,
) -> list[float]:
    parts = [entry.chunk_type, entry.content]
    text = "\n".join(parts)
    return await embed_text(_truncate_text(text), client)


async def embed_profile(
    knowledge_dir: str = "./knowledge",
    client: Optional[AIClient] = None,
) -> list[float]:
    from pathlib import Path
    from services.knowledge.parser import parse_knowledge_base

    entries = parse_knowledge_base(Path(knowledge_dir))
    if not entries:
        raise ValueError(f"No knowledge entries found in {knowledge_dir}")

    all_text = "\n\n".join(e.content for e in entries)
    chunks = chunk_text(all_text, max_tokens=_MAX_TOKENS)

    c = client or get_embed_client()

    embeddings = []
    for chunk in chunks[:20]:
        emb = await c.embed(chunk)
        embeddings.append(emb)

    if not embeddings:
        raise ValueError("No embeddings produced from profile")

    dim = len(embeddings[0])
    avg = [sum(e[i] for e in embeddings) / len(embeddings) for i in range(dim)]
    return _normalize(avg)
