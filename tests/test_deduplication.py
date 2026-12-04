from sqlmodel import Session

from apps.api.database import Job
from services.deduplication.deduplicator import compute_hash, is_duplicate


def test_hash_deterministic():
    h1 = compute_hash("Acme Corp", "Backend Engineer", "https://example.com/1")
    h2 = compute_hash("Acme Corp", "Backend Engineer", "https://example.com/1")
    assert h1 == h2


def test_hash_case_insensitive():
    h1 = compute_hash("ACME CORP", "BACKEND ENGINEER", "https://example.com/1")
    h2 = compute_hash("acme corp", "backend engineer", "https://example.com/1")
    assert h1 == h2


def test_hash_different_urls():
    h1 = compute_hash("Acme", "Engineer", "https://example.com/1")
    h2 = compute_hash("Acme", "Engineer", "https://example.com/2")
    assert h1 != h2


def test_hash_length():
    h = compute_hash("Acme", "Engineer", "https://example.com")
    assert len(h) == 64  # sha256 hex


def test_is_duplicate_false_for_new(session: Session):
    h = compute_hash("NewCo", "SWE", "https://newco.com/job/1")
    assert is_duplicate(h, session) is False


def test_is_duplicate_true_for_existing(session: Session):
    h = compute_hash("Dupe Corp", "Engineer", "https://dupe.com/1")
    job = Job(
        hash=h,
        source="test",
        url="https://dupe.com/1",
        title="Engineer",
        company="Dupe Corp",
    )
    session.add(job)
    session.commit()
    assert is_duplicate(h, session) is True


def test_is_duplicate_only_matches_exact_hash(session: Session):
    h1 = compute_hash("Alpha", "Dev", "https://alpha.com/1")
    h2 = compute_hash("Beta", "Dev", "https://beta.com/1")
    job = Job(hash=h1, source="test", url="https://alpha.com/1", title="Dev", company="Alpha")
    session.add(job)
    session.commit()
    assert is_duplicate(h1, session) is True
    assert is_duplicate(h2, session) is False
