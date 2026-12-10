"""Seed realistic Bangladesh properties into Postgres (idempotent).

Usage: uv run python -m scripts.seed_properties
"""

import asyncio
import json
from pathlib import Path

from app.db.session import SessionLocal
from app.modules.properties.models import Property
from app.modules.properties.repositories import PropertyRepository
from app.modules.properties.schemas import PropertyCreate

DATA_FILE = Path(__file__).resolve().parent / "data" / "properties.json"


async def main() -> None:
    raw_items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    created = 0
    skipped = 0

    async with SessionLocal() as session:
        repo = PropertyRepository(session)
        for raw in raw_items:
            data = PropertyCreate.model_validate(raw)
            if await repo.exists_by_slug(data.slug):
                skipped += 1
                continue
            await repo.add(Property(**data.model_dump()))
            created += 1
        await session.commit()

    print(f"Properties seeded: {created} created, {skipped} skipped (already present).")


if __name__ == "__main__":
    asyncio.run(main())
