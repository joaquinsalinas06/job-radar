import pytest

from apps.api.database import KnowledgeEntry
from services.cv.validator import validate_cv, ValidationResult


def _entry(content: str) -> KnowledgeEntry:
    return KnowledgeEntry(
        source_file="test.md",
        chunk_index=0,
        chunk_type="body",
        content=content,
    )


KNOWN_TEXT = (
    "Reduced API response time from 800ms to 120ms by introducing Redis caching."
)

KNOWLEDGE = [_entry(KNOWN_TEXT)]


def test_valid_bullet_passes():
    latex = r"\begin{itemize}\item " + KNOWN_TEXT + r"\end{itemize}"
    result = validate_cv(latex, KNOWLEDGE)
    assert result.valid
    assert result.violations == []


def test_unknown_bullet_fails():
    latex = r"\begin{itemize}\item Invented a magic quantum database from scratch.\end{itemize}"
    result = validate_cv(latex, KNOWLEDGE)
    assert not result.valid
    assert len(result.violations) >= 1


def test_validation_result_type():
    result = validate_cv("", KNOWLEDGE)
    assert isinstance(result, ValidationResult)
    assert result.valid


def test_metric_in_knowledge_passes():
    # "800ms" and "120ms" are in KNOWN_TEXT
    latex = r"\begin{itemize}\item " + KNOWN_TEXT + r"\end{itemize}"
    result = validate_cv(latex, KNOWLEDGE)
    assert result.valid


def test_invented_metric_flagged():
    # "9999ms" is NOT in any knowledge entry
    inv = "Reduced latency by 9999ms using magic."
    latex = r"\begin{itemize}\item " + inv + r"\end{itemize}"
    result = validate_cv(latex, [_entry("Some other content")])
    # Should flag either the bullet or the metric
    assert not result.valid


def test_empty_latex_valid():
    result = validate_cv("No items here", KNOWLEDGE)
    assert result.valid
    assert result.violations == []


def test_multiple_entries_searched():
    entries = [
        _entry("First knowledge chunk content A"),
        _entry("Second knowledge chunk content B"),
    ]
    latex = r"\begin{itemize}\item Second knowledge chunk content B\end{itemize}"
    result = validate_cv(latex, entries)
    assert result.valid


def test_latex_commands_stripped_for_matching():
    # Bullet with LaTeX formatting should still match
    knowledge_text = "Reduced API response time from 800ms to 120ms."
    latex = r"\begin{itemize}\item Reduced API response time from \textbf{800ms} to 120ms.\end{itemize}"
    result = validate_cv(latex, [_entry(knowledge_text)])
    assert result.valid
