#!/usr/bin/env python3
"""
Re-score jobs against the current knowledge base / user profile.

Usage:
    python scripts/rescore.py              # re-score ALL jobs
    python scripts/rescore.py --job-id 42  # single job
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlmodel import Session, select

from apps.api.database import Job, create_db_and_tables, engine
from services.embeddings.client import embed_profile
from services.llm.client import OllamaClient
from services.matching.profile import load_profile
from services.matching.scorer import score_job


async def _build_profile():
    profile = load_profile()
    client = OllamaClient()
    if await client._health_check():
        profile.embedding = await embed_profile(client=client)
    else:
        print("Warning: Ollama unavailable — semantic component will score 0")
        profile.embedding = None
    return profile


async def _rescore_job(job: Job, profile, conn) -> float:
    result = await score_job(job, profile, conn)
    job.match_score = result.match_score
    job.semantic_score = result.semantic
    job.keyword_score = result.keyword
    job.skill_score = result.skill
    job.seniority_score = result.seniority
    job.preferences_score = result.preferences
    job.score_breakdown = {
        "semantic": result.semantic,
        "keyword": result.keyword,
        "skill": result.skill,
        "seniority": result.seniority,
        "preferences": result.preferences,
    }
    job.skill_gaps = result.skill_gaps
    job.updated_at = datetime.now(timezone.utc)
    return result.match_score


async def main() -> None:
    parser = argparse.ArgumentParser(description="Re-score jobs against current knowledge base")
    parser.add_argument("--job-id", type=int, help="Re-score a single job by ID")
    args = parser.parse_args()

    create_db_and_tables()
    profile = await _build_profile()

    with engine.connect() as conn:
        with Session(engine) as session:
            if args.job_id:
                job = session.get(Job, args.job_id)
                if not job:
                    print(f"Job {args.job_id} not found")
                    sys.exit(1)
                score = await _rescore_job(job, profile, conn)
                session.add(job)
                session.commit()
                conn.commit()
                print(f"Job {job.id}: {job.title} @ {job.company} — score {score:.2%}")
            else:
                jobs = session.exec(select(Job)).all()
                total = len(jobs)
                print(f"Re-scoring {total} jobs...")
                done = 0
                errors = 0
                for job in jobs:
                    try:
                        score = await _rescore_job(job, profile, conn)
                        session.add(job)
                        done += 1
                        if done % 50 == 0:
                            print(f"  {done}/{total}...")
                    except Exception as exc:
                        errors += 1
                        print(f"  ! Job {job.id}: {exc}")
                session.commit()
                conn.commit()
                print(f"\nDone — {done} scored, {errors} errors")


if __name__ == "__main__":
    asyncio.run(main())
