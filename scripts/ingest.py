#!/usr/bin/env python3
"""Manual ingestion trigger. Usage: python scripts/ingest.py [--source SOURCE ...]"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")  # Windows terminal Unicode fix

sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.api.database import create_db_and_tables
from services.ingestion.pipeline import run_pipeline


async def main() -> None:
    parser = argparse.ArgumentParser(description="Run the job ingestion pipeline")
    parser.add_argument("--source", action="append", dest="sources", help="Source to ingest (can repeat)")
    parser.add_argument("--dry-run", action="store_true", help="Fetch jobs but do not insert into DB")
    args = parser.parse_args()

    create_db_and_tables()
    print(f"Starting ingestion — sources: {args.sources or 'all'}{' [DRY RUN]' if args.dry_run else ''}\n")

    result = await run_pipeline(sources=args.sources, dry_run=args.dry_run)

    print(f"{'─' * 40}")
    print(f"  Inserted : {result.total_inserted}")
    print(f"  Skipped  : {result.total_skipped}")
    print(f"  Errors   : {result.total_errors}")
    print(f"{'─' * 40}")
    for r in result.results:
        icon = "✓" if r.success else "✗"
        print(f"  {icon} {r.source:15} +{r.count} jobs, {r.skipped} skipped, {len(r.errors)} errors")
        for err in r.errors[:3]:
            print(f"      ! {err}")
    print()


if __name__ == "__main__":
    asyncio.run(main())
