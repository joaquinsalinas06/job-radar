from collections.abc import Generator
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import sqlite_vec
from sqlalchemy import Column, JSON, event, text
from sqlmodel import Field, Session, SQLModel, create_engine

from apps.api.config import get_settings


def _make_engine():
    settings = get_settings()
    eng = create_engine(
        settings.database_url,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(eng, "connect")
    def _load_sqlite_vec(dbapi_conn, _):
        dbapi_conn.enable_load_extension(True)
        sqlite_vec.load(dbapi_conn)
        dbapi_conn.enable_load_extension(False)

    return eng


engine = _make_engine()


class Job(SQLModel, table=True):
    __tablename__ = "job"

    id: Optional[int] = Field(default=None, primary_key=True)
    hash: str = Field(unique=True, index=True)

    # Source
    source: str
    source_id: Optional[str] = None
    url: str
    title: str
    company: str
    location: Optional[str] = None
    apply_email: Optional[str] = None  # informal posts: "send your CV to ..."
    dedup_key: Optional[str] = Field(default=None, index=True)

    # Description
    description_raw: Optional[str] = None
    description_clean: Optional[str] = None

    # Extracted fields
    stack: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    seniority: Optional[str] = None
    remote_type: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_currency: Optional[str] = None
    salary_period: Optional[str] = None  # month | year | hour
    salary_monthly: Optional[float] = Field(default=None, index=True)  # soles per month, to compare
    benefits: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    offer_rating: Optional[str] = Field(default=None, index=True)  # buena | regular | mala
    offer: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))  # reasons, pros, cons
    role_type: Optional[str] = None
    ats_keywords: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))

    # Matching
    match_score: Optional[float] = Field(default=None, index=True)
    semantic_score: Optional[float] = None
    keyword_score: Optional[float] = None
    skill_score: Optional[float] = None
    seniority_score: Optional[float] = None
    preferences_score: Optional[float] = None
    score_breakdown: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    skill_gaps: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))

    # Relevance (Kev)
    relevance_prob: Optional[float] = None
    category: Optional[str] = None
    classified_by: Optional[str] = None
    discard_reason: Optional[str] = None
    location_note: Optional[str] = None  # why the location is doubtful
    review: Optional[str] = None  # Claude's "why it fits / gaps"
    insights: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))  # auto tags (job-brief)

    # Status
    status: str = Field(default="new")

    # Timestamps
    posted_at: Optional[datetime] = None
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class KnowledgeEntry(SQLModel, table=True):
    __tablename__ = "knowledgeentry"

    id: Optional[int] = Field(default=None, primary_key=True)
    source_file: str
    chunk_index: int
    chunk_type: str
    content: str
    entry_metadata: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    embedding_model: Optional[str] = None
    embedding: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))


class CVGeneration(SQLModel, table=True):
    __tablename__ = "cvgeneration"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id")
    pdf_path: Optional[str] = None
    latex_source: Optional[str] = None
    selected_bullets: Optional[list] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    ats_score: Optional[float] = None
    custom: bool = Field(default=False)  # chosen by you in the editor: this is the one that gets sent
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ChatThread(SQLModel, table=True):
    __tablename__ = "chatthread"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: Optional[int] = Field(default=None, foreign_key="job.id", index=True)
    title: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ChatMessage(SQLModel, table=True):
    __tablename__ = "chatmessage"

    id: Optional[int] = Field(default=None, primary_key=True)
    thread_id: int = Field(foreign_key="chatthread.id", index=True)
    role: str  # user | assistant
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Feedback(SQLModel, table=True):
    __tablename__ = "feedback"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    signal: str  # up | down | applied | rejected | interview
    comment: Optional[str] = None
    processed: bool = False  # already folded into memoria.md
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Application(SQLModel, table=True):
    __tablename__ = "application"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id", index=True)
    cv_generation_id: Optional[int] = Field(default=None, foreign_key="cvgeneration.id")
    mode: str = "review"  # review | auto
    status: str = "drafted"  # drafted | sent | needs_review | failed
    answers: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    screenshot_path: Optional[str] = None
    error: Optional[str] = None
    form_url: Optional[str] = None
    record_dir: Optional[str] = None  # data/applications/<id>: what was sent, exactly
    submitted_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class Proposal(SQLModel, table=True):
    """One question to you before one send: "this is what I filled, may I send it?"."""
    __tablename__ = "proposal"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True)  # what you write back: "A12 si"
    application_id: int = Field(foreign_key="application.id", index=True)
    digest: str  # fingerprint of the answers and CV you approve; any change needs a new yes
    summary: Optional[dict] = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    status: str = Field(default="pending", index=True)  # pending | approved | rejected | changes | expired | superseded
    channel: str = "file"
    answer_text: Optional[str] = None
    answered_via: Optional[str] = None  # channel name, or "web" when you approved in the app
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime
    answered_at: Optional[datetime] = None


def _migrate_new_columns(conn) -> None:
    """Add columns introduced in Phase 3 to existing job table without Alembic."""
    new_cols = [
        ("seniority_score", "FLOAT"),
        ("preferences_score", "FLOAT"),
        ("score_breakdown", "JSON"),
        ("location", "VARCHAR"),
        ("apply_email", "VARCHAR"),
        ("dedup_key", "VARCHAR"),
        ("relevance_prob", "FLOAT"),
        ("category", "VARCHAR"),
        ("classified_by", "VARCHAR"),
        ("discard_reason", "VARCHAR"),
        ("review", "VARCHAR"),
        ("insights", "JSON"),
        ("location_note", "VARCHAR"),
        ("salary_currency", "VARCHAR"),
        ("salary_period", "VARCHAR"),
        ("salary_monthly", "FLOAT"),
        ("benefits", "JSON"),
        ("offer_rating", "VARCHAR"),
        ("offer", "JSON"),
    ]
    for col_name, col_type in new_cols:
        try:
            conn.execute(text(f"ALTER TABLE job ADD COLUMN {col_name} {col_type}"))
        except Exception:
            pass  # column already exists
    try:
        conn.execute(text("ALTER TABLE cvgeneration ADD COLUMN custom BOOLEAN NOT NULL DEFAULT 0"))
    except Exception:
        pass  # column already exists
    for col_name, col_type in (("form_url", "VARCHAR"), ("record_dir", "VARCHAR"), ("submitted_at", "DATETIME")):
        try:
            conn.execute(text(f"ALTER TABLE application ADD COLUMN {col_name} {col_type}"))
        except Exception:
            pass  # column already exists


def _create_vec_tables(conn) -> None:
    conn.execute(text(
        "CREATE VIRTUAL TABLE IF NOT EXISTS job_embeddings "
        "USING vec0(embedding float[768])"
    ))
    conn.execute(text(
        "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_embeddings "
        "USING vec0(embedding float[768])"
    ))


def create_db_and_tables() -> None:
    url = engine.url.database
    if url and url != ":memory:":
        Path(url).parent.mkdir(parents=True, exist_ok=True)
    SQLModel.metadata.create_all(engine)
    with engine.connect() as conn:
        _migrate_new_columns(conn)
        _create_vec_tables(conn)
        conn.commit()


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
