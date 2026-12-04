import pytest
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from apps.api.database import CVGeneration, Job, KnowledgeEntry


def _make_job(hash_val: str = "abc123") -> Job:
    return Job(
        hash=hash_val,
        source="linkedin",
        url="https://example.com/job/1",
        title="Backend Engineer",
        company="Acme Corp",
    )


def test_job_create(session: Session):
    job = _make_job()
    session.add(job)
    session.commit()
    session.refresh(job)
    assert job.id is not None
    assert job.status == "new"
    assert job.hash == "abc123"


def test_job_hash_unique_constraint(session: Session):
    session.add(_make_job("dupe"))
    session.commit()
    session.add(_make_job("dupe"))
    with pytest.raises(IntegrityError):
        session.commit()


def test_job_json_fields(session: Session):
    job = Job(
        hash="json_test",
        source="linkedin",
        url="https://example.com/2",
        title="SWE",
        company="Beta Inc",
        stack=["Python", "FastAPI"],
        ats_keywords=["async", "REST"],
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    assert job.stack == ["Python", "FastAPI"]
    assert job.ats_keywords == ["async", "REST"]


def test_job_select(session: Session):
    session.add(_make_job("sel1"))
    session.add(_make_job("sel2"))
    session.commit()
    results = session.exec(select(Job)).all()
    assert len(results) == 2


def test_knowledge_entry_create(session: Session):
    entry = KnowledgeEntry(
        source_file="experience/example.md",
        chunk_index=0,
        chunk_type="experience",
        content="Led backend services for B2B SaaS.",
        entry_metadata={"company": "Acme"},
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    assert entry.id is not None
    assert entry.entry_metadata == {"company": "Acme"}


def test_cv_generation_fk(session: Session):
    job = _make_job("cv_fk")
    session.add(job)
    session.commit()
    session.refresh(job)

    cv = CVGeneration(
        job_id=job.id,
        pdf_path="/data/generated_cvs/cv.pdf",
        selected_bullets=["Built async queue", "Reduced latency 40%"],
        ats_score=0.87,
    )
    session.add(cv)
    session.commit()
    session.refresh(cv)
    assert cv.id is not None
    assert cv.job_id == job.id
    assert cv.ats_score == pytest.approx(0.87)
