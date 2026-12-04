import pytest

from services.extraction.regex_extractors import extract_remote_type, extract_salary, extract_seniority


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

@pytest.mark.parametrize("text,expected_min,expected_max", [
    ("Salary: $120k-$180k per year", 120_000, 180_000),
    ("Compensation: $120K–$180K", 120_000, 180_000),
    ("Pay range: $150,000-$200,000", 150_000, 200_000),
    ("$80k base salary", 80_000, None),
    ("$120,000 annually", 120_000, None),
    ("$45-$65/hour depending on experience", 45 * 2080, 65 * 2080),
    ("$50/hr contract rate", 50 * 2080, None),
    ("Competitive salary, no range listed", None, None),
])
def test_extract_salary(text, expected_min, expected_max):
    sal_min, sal_max = extract_salary(text)
    assert sal_min == expected_min
    assert sal_max == expected_max


def test_salary_k_notation_multiplication():
    lo, hi = extract_salary("$90k to $130k")
    assert lo == 90_000
    assert hi == 130_000


def test_salary_hourly_annualizes():
    lo, hi = extract_salary("$60-$80/hour")
    assert lo == 60 * 2080
    assert hi == 80 * 2080
