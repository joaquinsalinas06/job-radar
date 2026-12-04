import json
import struct
from typing import Optional

import structlog
from sqlalchemy import text

logger = structlog.get_logger(__name__)

_EMB_DIM = 768


def serialize_f32(vector: list[float]) -> bytes:
    return struct.pack(f"{len(vector)}f", *vector)


def upsert_job_embedding(job_id: int, embedding: list[float], conn) -> None:
    conn.execute(
        text("DELETE FROM job_embeddings WHERE rowid = :rid"),
        {"rid": job_id},
    )
    conn.execute(
        text("INSERT INTO job_embeddings(rowid, embedding) VALUES (:rid, :emb)"),
        {"rid": job_id, "emb": serialize_f32(embedding)},
    )


def upsert_knowledge_embedding(entry_id: int, embedding: list[float], conn) -> None:
    conn.execute(
        text("DELETE FROM knowledge_embeddings WHERE rowid = :rid"),
        {"rid": entry_id},
    )
    conn.execute(
        text("INSERT INTO knowledge_embeddings(rowid, embedding) VALUES (:rid, :emb)"),
        {"rid": entry_id, "emb": serialize_f32(embedding)},
    )


def search_similar_jobs(
    query_embedding: list[float],
    limit: int,
    conn,
) -> list[tuple[int, float]]:
    rows = conn.execute(
        text(
            "SELECT rowid, distance FROM job_embeddings "
            "WHERE embedding MATCH :q AND k = :k "
            "ORDER BY distance"
        ),
        {"q": serialize_f32(query_embedding), "k": limit},
    ).fetchall()
    return [(row[0], row[1]) for row in rows]


def get_job_embedding(job_id: int, conn) -> Optional[list[float]]:
    row = conn.execute(
        text("SELECT embedding FROM job_embeddings WHERE rowid = :rid"),
        {"rid": job_id},
    ).fetchone()
    if row is None:
        return None
    raw = row[0]
    if isinstance(raw, (bytes, bytearray)):
        n = len(raw) // 4
        return list(struct.unpack(f"{n}f", raw))
    # JSON string fallback
    return json.loads(raw)
