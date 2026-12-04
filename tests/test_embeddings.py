import math
import struct

import pytest

from services.embeddings.chunker import chunk_text
from services.embeddings.store import serialize_f32, get_job_embedding, upsert_job_embedding


# ── chunk_text ─────────────────────────────────────────────────────────────


def test_chunk_short_text_single_chunk():
    text = "Short paragraph."
    chunks = chunk_text(text, max_tokens=512)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_empty_returns_empty():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_long_text_splits():
    # ~600 tokens of text (approx 2400 chars)
    para = "word " * 80  # ~400 chars ≈ 100 tokens per paragraph
    long_text = (para + "\n\n") * 8  # 8 paragraphs ≈ 800 tokens
    chunks = chunk_text(long_text, max_tokens=200)
    assert len(chunks) > 1


def test_chunk_preserves_content():
    text = "First paragraph.\n\nSecond paragraph."
    chunks = chunk_text(text, max_tokens=5)  # force split
    combined = " ".join(chunks)
    assert "First paragraph" in combined
    assert "Second paragraph" in combined


# ── serialize_f32 ──────────────────────────────────────────────────────────


def test_serialize_f32_length():
    vec = [0.1] * 768
    data = serialize_f32(vec)
    assert len(data) == 768 * 4  # 4 bytes per float32


def test_serialize_f32_roundtrip():
    vec = [float(i) / 100 for i in range(8)]
    data = serialize_f32(vec)
    recovered = list(struct.unpack("8f", data))
    for a, b in zip(vec, recovered):
        assert abs(a - b) < 1e-5


# ── embedding store ────────────────────────────────────────────────────────


def test_upsert_and_get_job_embedding(conn):
    dim = 768
    emb = [1.0 / math.sqrt(dim)] * dim  # unit vector
    upsert_job_embedding(1, emb, conn)

    result = get_job_embedding(1, conn)
    assert result is not None
    assert len(result) == dim
    for a, b in zip(emb, result):
        assert abs(a - b) < 1e-5


def test_get_missing_embedding_returns_none(conn):
    result = get_job_embedding(9999, conn)
    assert result is None


def test_upsert_overwrites_existing(conn):
    dim = 768
    emb1 = [0.0] * dim
    emb2 = [1.0 / math.sqrt(dim)] * dim
    upsert_job_embedding(42, emb1, conn)
    upsert_job_embedding(42, emb2, conn)

    result = get_job_embedding(42, conn)
    assert result is not None
    # Should be emb2, not emb1
    assert abs(result[0] - emb2[0]) < 1e-5


# ── embedding normalization ────────────────────────────────────────────────


def test_normalize_unit_vector():
    from services.embeddings.client import _normalize
    v = [3.0, 4.0]  # length = 5
    n = _normalize(v)
    norm = math.sqrt(sum(x * x for x in n))
    assert abs(norm - 1.0) < 1e-6


def test_normalize_zero_vector_unchanged():
    from services.embeddings.client import _normalize
    v = [0.0, 0.0, 0.0]
    assert _normalize(v) == v
