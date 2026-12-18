"""
Re-score every job against your current knowledge base and ranking config.

Usage: python scripts/rescore.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlmodel import Session

from apps.api.database import create_db_and_tables, engine
from services.matching.engine import score_all_jobs


async def main() -> None:
    create_db_and_tables()
    with engine.connect() as conn, Session(engine) as session:
        print(f"Done — {await score_all_jobs(session, conn)} scored")


if __name__ == "__main__":
    asyncio.run(main())
