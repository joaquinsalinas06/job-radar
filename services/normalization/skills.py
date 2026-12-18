"""One name per technology: React, React.js and ReactJS compare as the same skill."""
import re
from functools import lru_cache
from pathlib import Path

import yaml

_ALIASES_PATH = Path(__file__).parent.parent.parent / "config" / "skill_aliases.yaml"


@lru_cache
def load_aliases() -> dict[str, list[str]]:
    data = yaml.safe_load(_ALIASES_PATH.read_text(encoding="utf-8")) or {}
    return {str(k).lower(): [str(v).lower() for v in vs] for k, vs in data.items()}


def canonical(term: str) -> str:
    key = " ".join(term.lower().split())
    for name, variants in load_aliases().items():
        if key == name or key in variants:
            return name
    return key


def canonical_set(terms) -> set[str]:
    return {canonical(t) for t in terms}


def term_pattern(term: str) -> re.Pattern:
    """Whole-term match: 'java' not in 'javascript', 'js' not in 'node.js'."""
    return re.compile(rf"(?<![\w.]){re.escape(term)}s?(?![\w+#])", re.I)
