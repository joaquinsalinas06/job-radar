import re

# ── Seniority ──────────────────────────────────────────────────────────────

_SENIORITY_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(staff)\b", re.I), "staff"),
    (re.compile(r"\b(principal)\b", re.I), "principal"),
    (re.compile(r"\b(lead|tech lead)\b", re.I), "lead"),
    (re.compile(r"\b(senior|sr\.?)\b", re.I), "senior"),
    (re.compile(r"\b(mid[\-\s]?level|intermediate)\b", re.I), "mid"),
    (re.compile(r"\b(junior|jr\.?)\b", re.I), "junior"),
    (re.compile(r"\b(intern|internship)\b", re.I), "intern"),
]


def extract_seniority(text: str) -> str | None:
    for pattern, label in _SENIORITY_PATTERNS:
        if pattern.search(text):
            return label
    return None


# ── Remote type ────────────────────────────────────────────────────────────

_REMOTE_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"\b(fully[\s\-]remote|100%[\s\-]remote|remote[\s\-]first|remote[\s\-]only)\b", re.I), "remote"),
    (re.compile(r"\b(hybrid)\b", re.I), "hybrid"),
    (re.compile(r"\b(on[\s\-]?site|onsite|in[\s\-]office|office[\s\-]based|in[\s\-]person)\b", re.I), "onsite"),
    (re.compile(r"\b(remote)\b", re.I), "remote"),
]


def extract_remote_type(text: str) -> str | None:
    for pattern, label in _REMOTE_PATTERNS:
        if pattern.search(text):
            return label
    return None


# ── Salary ─────────────────────────────────────────────────────────────────

_HOURLY_ANNUAL_MULTIPLIER = 2080  # 40h × 52w

_SALARY_PATTERNS: list[tuple[re.Pattern, str]] = [
    # $120k-$180k or $120K–$180K
    (
        re.compile(r"\$(\d{2,3})[kK]\s*[-–—to]+\s*\$?(\d{2,3})[kK]"),
        "k_range",
    ),
    # $120,000-$180,000 or $120000–$180000
    (
        re.compile(r"\$(\d{2,3}(?:,\d{3})?)\s*[-–—to]+\s*\$?(\d{2,3}(?:,\d{3})?)(?!\s*/\s*h)"),
        "full_range",
    ),
    # $120k single
    (re.compile(r"\$(\d{2,3})[kK](?!\s*/\s*h)"), "k_single"),
    # $120,000 single
    (re.compile(r"\$(\d{2,3}(?:,\d{3}))(?!\s*/\s*h)"), "full_single"),
    # $45-$65/hour or $45/hr
    (re.compile(r"\$(\d{2,3})\s*[-–—to]+\s*\$?(\d{2,3})\s*/\s*h(?:ou?r)?"), "hourly_range"),
    (re.compile(r"\$(\d{2,3})\s*/\s*h(?:ou?r)?"), "hourly_single"),
]


def _parse_num(s: str) -> int:
    return int(s.replace(",", ""))


def extract_salary(text: str) -> tuple[int | None, int | None]:
    for pattern, kind in _SALARY_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        if kind == "k_range":
            return _parse_num(m.group(1)) * 1000, _parse_num(m.group(2)) * 1000
        if kind == "full_range":
            return _parse_num(m.group(1)), _parse_num(m.group(2))
        if kind == "k_single":
            v = _parse_num(m.group(1)) * 1000
            return v, None
        if kind == "full_single":
            v = _parse_num(m.group(1))
            return v, None
        if kind == "hourly_range":
            lo = _parse_num(m.group(1)) * _HOURLY_ANNUAL_MULTIPLIER
            hi = _parse_num(m.group(2)) * _HOURLY_ANNUAL_MULTIPLIER
            return lo, hi
        if kind == "hourly_single":
            v = _parse_num(m.group(1)) * _HOURLY_ANNUAL_MULTIPLIER
            return v, None
    return None, None
