from collections.abc import Generator
from datetime import datetime, timezone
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

    # Description
    description_raw: Optional[str] = None
    description_clean: Optional[str] = None

    # Extracted fields
    stack: Optional[list] = Field(default=None, sa_column=Column(JSON))
    seniority: Optional[str] = None
    remote_type: Optional[str] = None
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    role_type: Optional[str] = None
    ats_keywords: Optional[list] = Field(default=None, sa_column=Column(JSON))

    # Matching
    match_score: Optional[float] = Field(default=None, index=True)
    semantic_score: Optional[float] = None
    keyword_score: Optional[float] = None
    skill_score: Optional[float] = None
    seniority_score: Optional[float] = None
    preferences_score: Optional[float] = None
    score_breakdown: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    skill_gaps: Optional[list] = Field(default=None, sa_column=Column(JSON))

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
    entry_metadata: Optional[dict] = Field(default=None, sa_column=Column(JSON))
    embedding_model: Optional[str] = None
    embedding: Optional[list] = Field(default=None, sa_column=Column(JSON))


class CVGeneration(SQLModel, table=True):
    __tablename__ = "cvgeneration"

    id: Optional[int] = Field(default=None, primary_key=True)
    job_id: int = Field(foreign_key="job.id")
    pdf_path: Optional[str] = None
    latex_source: Optional[str] = None
    selected_bullets: Optional[list] = Field(default=None, sa_column=Column(JSON))
    ats_score: Optional[float] = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def _migrate_new_columns(conn) -> None:
    """Add columns introduced in Phase 3 to existing job table without Alembic."""
    new_cols = [
        ("seniority_score", "FLOAT"),
        ("preferences_score", "FLOAT"),
        ("score_breakdown", "JSON"),
    ]
    for col_name, col_type in new_cols:
        try:
            conn.execute(text(f"ALTER TABLE job ADD COLUMN {col_name} {col_type}"))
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
    SQLModel.metadata.create_all(engine)
    with engine.connect() as conn:
        _migrate_new_columns(conn)
        _create_vec_tables(conn)
        conn.commit()


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
