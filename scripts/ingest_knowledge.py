"""Chunk, embed, and store Bangladesh real-estate policies + active properties.

Usage: uv run python -m scripts.ingest_knowledge
"""

import asyncio

from app.db.session import SessionLocal
from app.integrations.embeddings.dependencies import get_embedding_client
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService


async def main() -> None:
    async with SessionLocal() as session:
        service = KnowledgeService(KnowledgeRepository(session), get_embedding_client())
        result = await service.ingest_all(
            on_item=lambda src, title: print(f"  [{src}] {title}")
        )
        await session.commit()
    print(
        f"Ingested {result.policies} policy sections + {result.properties} properties "
        f"= {result.total} chunks."
    )


if __name__ == "__main__":
    asyncio.run(main())
