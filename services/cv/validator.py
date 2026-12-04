import re
from dataclasses import dataclass, field

from apps.api.database import KnowledgeEntry


@dataclass
class ValidationResult:
    valid: bool
    violations: list[str] = field(default_factory=list)


def _extract_items_from_latex(latex: str) -> list[str]:
    """Extract all \\item content from a LaTeX string."""
    pattern = re.compile(
        r"\\item\s+(.*?)(?=\\item|\\end\{itemize\}|\\end\{enumerate\}|$)",
        re.DOTALL,
    )
    items = []
    for m in pattern.finditer(latex):
        content = m.group(1).strip()
        # Strip simple LaTeX commands to get plain text
        content = re.sub(r"\\[a-zA-Z]+\{([^}]*)\}", r"\1", content)
        content = re.sub(r"\\[a-zA-Z]+", " ", content)
        content = re.sub(r"\s{2,}", " ", content).strip()
        if content:
            items.append(content)
    return items


def _extract_numbers(text: str) -> list[str]:
    """Find all numeric values and percentages in text."""
    return re.findall(r"\b\d[\d,]*(?:\.\d+)?(?:%|k|M|ms|s)?\b", text)


def validate_cv(
    latex_content: str,
    knowledge_entries: list[KnowledgeEntry],
) -> ValidationResult:
    """Verify all CV bullets exist verbatim in the knowledge base.

    Checks:
    1. Each \\item content must appear in at least one KnowledgeEntry.
    2. Each numeric metric in the CV must appear in at least one KnowledgeEntry.
    """
    all_knowledge_text = "\n".join(e.content for e in knowledge_entries).lower()

    violations: list[str] = []
    items = _extract_items_from_latex(latex_content)

    for item in items:
        item_lower = item.lower()

        # Check bullet exists in knowledge base (substring match on cleaned text)
        # Use first ~80 chars as fingerprint to allow minor LaTeX formatting diffs
        fingerprint = item_lower[:80].strip()
        if fingerprint and fingerprint not in all_knowledge_text:
            violations.append(f"Bullet not found in knowledge base: '{item[:120]}'")
            continue

        # Check numeric metrics exist in knowledge base
        numbers = _extract_numbers(item)
        for num in numbers:
            if num not in all_knowledge_text:
                violations.append(
                    f"Metric '{num}' in bullet not found in knowledge base: '{item[:80]}'"
                )

    return ValidationResult(valid=len(violations) == 0, violations=violations)
