"""Recruiter boolean search is literal: write a skill the way the job writes it."""
from services.normalization.skills import canonical, load_aliases, term_pattern


def job_spellings(description: str, job_terms: list[str]) -> dict[str, str]:
    """{canonical: exact spelling found in the posting} for skills with variants."""
    found: dict[str, str] = {}
    for term in job_terms:
        name = canonical(term)
        for spelling in sorted((name, *load_aliases().get(name, [])), key=len, reverse=True):
            if match := term_pattern(spelling).search(description):
                found[name] = match.group(0)
                break
    return found


def apply_spellings(text: str, pending: dict[str, str]) -> str:
    """Swap the user's spelling for the job's, at most once per skill (mutates `pending`).

    Only renames a skill the user already lists; it can never add one.
    """
    for name, wanted in list(pending.items()):
        for spelling in sorted((name, *load_aliases().get(name, [])), key=len, reverse=True):
            if match := term_pattern(spelling).search(text):
                if match.group(0).lower() != wanted.lower():
                    text = text[: match.start()] + wanted + text[match.end():]
                del pending[name]
                break
    return text
