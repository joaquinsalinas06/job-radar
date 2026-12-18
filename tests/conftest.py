import os

# Tests never read your real data, whatever .env says.
os.environ["KNOWLEDGE_DIR"] = "./knowledge"

import sqlite_vec
import pytest
from sqlalchemy import event, text
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool


@pytest.fixture(name="engine")
def engine_fixture():
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def _load_vec(dbapi_conn, _):
        dbapi_conn.enable_load_extension(True)
        sqlite_vec.load(dbapi_conn)
        dbapi_conn.enable_load_extension(False)

    SQLModel.metadata.create_all(test_engine)

    with test_engine.connect() as conn:
        conn.execute(text(
            "CREATE VIRTUAL TABLE IF NOT EXISTS job_embeddings "
            "USING vec0(embedding float[768])"
        ))
        conn.execute(text(
            "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_embeddings "
            "USING vec0(embedding float[768])"
        ))
        conn.commit()

    yield test_engine
    SQLModel.metadata.drop_all(test_engine)


@pytest.fixture(name="session")
def session_fixture(engine):
    with Session(engine) as session:
        yield session


@pytest.fixture(name="conn")
def conn_fixture(engine):
    with engine.connect() as conn:
        yield conn
