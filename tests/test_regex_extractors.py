import pytest

from services.extraction.regex_extractors import extract_remote_type, extract_seniority


# ── Seniority ──────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,expected", [
    ("We are looking for a Senior Python Engineer", "senior"),
    ("Sr. Software Engineer at our startup", "senior"),
    ("Junior Backend Developer — entry level welcome", "junior"),
    ("Jr. Developer, 0-2 years experience", "junior"),
    ("Mid-level engineer with 3+ years", "mid"),
    ("Intermediate Software Engineer", "mid"),
    ("Staff Engineer to lead platform efforts", "staff"),
    ("Principal Engineer, distributed systems", "principal"),
    ("Tech Lead for the data platform", "lead"),
    ("Software Engineer Intern", "intern"),
    ("No level mentioned anywhere in this text", None),
])
def test_extract_seniority(text, expected):
    assert extract_seniority(text) == expected


# ── Remote type ────────────────────────────────────────────────────────────

@pytest.mark.parametrize("text,expected", [
    ("This is a fully remote position", "remote"),
    ("100% remote — work from anywhere", "remote"),
    ("We offer a hybrid schedule, 2 days in office", "hybrid"),
    ("On-site role in San Francisco, CA", "onsite"),
    ("Onsite position, relocation required", "onsite"),
    ("In-office work required, no remote", "onsite"),
    ("We are a remote-first company", "remote"),
    ("Remote work available for qualified candidates", "remote"),
    ("No location preference mentioned", None),
])
def test_extract_remote_type(text, expected):
    assert extract_remote_type(text) == expected


# ── Salary ─────────────────────────────────────────────────────────────────

def test_extract_tech_matches_whole_terms_only():
    from services.extraction.regex_extractors import extract_tech

    found = extract_tech("We use JavaScript, REST APIs and C++. The rest is up to you.")
    assert "javascript" in found and "rest api" in found and "c++" in found
    assert "java" not in found
