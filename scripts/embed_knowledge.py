#!/usr/bin/env python3
"""Embed knowledge base chunks into sqlite-vec.

Usage: python scripts/embed_knowledge.py
"""

import asyncio
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).parent.parent))

from apps.api.database import KnowledgeEntry, create_db_and_tables, engine
from apps.api.config import get_settings
from services.embeddings.client import embed_knowledge_entry
from services.embeddings.store import upsert_knowledge_embedding
from services.knowledge.parser import parse_knowledge_base
from services.llm.factory import get_embed_client
from sqlalchemy import text
from sqlmodel import Session, select


async def main() -> None:
    settings = get_settings()
    create_db_and_tables()

    client = get_embed_client()
    if not await client.is_available():
        print("ERROR: AI provider not available:", settings.ai_provider)
        sys.exit(1)

    base = Path(settings.knowledge_dir)
    entries = parse_knowledge_base(base)

    if not entries:
        print(f"No knowledge entries found in {base}")
        sys.exit(0)

    print(f"Found {len(entries)} chunks in {base}")

    with engine.connect() as conn:
        existing_ids = {
            row[0]
            for row in conn.execute(text("SELECT rowid FROM knowledge_embeddings")).fetchall()
        }

        with Session(engine) as session:
            # Sync knowledge entries to DB
            new_count = updated_count = 0
            for entry in entries:
                existing = session.exec(
                    select(KnowledgeEntry)
                    .where(KnowledgeEntry.source_file == entry.source_file)
                    .where(KnowledgeEntry.chunk_index == entry.chunk_index)
                ).first()

                if existing:
                    existing.content = entry.content
                    existing.entry_metadata = entry.entry_metadata
                    db_entry = existing
                    updated_count += 1
                else:
                    session.add(entry)
                    session.flush()
                    db_entry = entry
                    new_count += 1

                session.commit()  # release SQLite's write lock before the vector connection writes
                try:
                    emb = await embed_knowledge_entry(db_entry, client)
                    upsert_knowledge_embedding(db_entry.id, emb, conn)
                    conn.commit()
                except Exception as exc:
                    print(f"  ! Embed failed for {db_entry.source_file}[{db_entry.chunk_index}]: {exc}")

            session.commit()
        conn.commit()

    print(f"Done. {new_count} new, {updated_count} updated, {len(entries)} total chunks processed.")


if __name__ == "__main__":
    asyncio.run(main())
