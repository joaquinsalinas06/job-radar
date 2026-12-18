from pathlib import Path

import pytest

from services.knowledge.parser import parse_knowledge_base


FIXTURE_ROOT = Path(__file__).parent / "fixtures" / "knowledge"


def test_parse_returns_entries():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    assert len(entries) > 0


def test_parse_example_chunk_type():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    exp_entries = [e for e in entries if e.chunk_type == "experience"]
    assert len(exp_entries) > 0


def test_parse_example_metadata():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    exp = next(e for e in entries if e.source_file == "experience/example.md")
    assert exp.entry_metadata is not None
    assert exp.entry_metadata.get("company") == "Acme Corp"
    assert exp.entry_metadata.get("role") == "Backend Software Engineer"
    assert isinstance(exp.entry_metadata.get("stack"), list)


def test_parse_example_chunks():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    exp_chunks = [e for e in entries if e.source_file == "experience/example.md"]
    # example.md has 3 ## sections → 3 chunks
    assert len(exp_chunks) == 3


def test_parse_chunk_content_nonempty():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    for entry in entries:
        assert entry.content.strip() != ""


def test_parse_chunk_index_sequential():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    file_chunks = [e for e in entries if e.source_file == "experience/example.md"]
    indices = [e.chunk_index for e in file_chunks]
    assert indices == list(range(len(indices)))


def test_parse_embedding_none():
    entries = parse_knowledge_base(FIXTURE_ROOT)
    for entry in entries:
        assert entry.embedding is None
        assert entry.embedding_model is None
