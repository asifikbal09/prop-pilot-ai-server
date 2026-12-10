"""Seed realistic Bangladesh buyer/renter leads into Postgres (idempotent).

Usage: uv run python -m scripts.seed_leads
"""

import asyncio
import json
from pathlib import Path

from app.db.session import SessionLocal
from app.modules.leads.repositories import LeadRepository
from app.modules.leads.schemas import LeadCreate
from app.modules.leads.services import LeadService
from app.modules.properties.repositories import PropertyRepository

DATA_FILE = Path(__file__).resolve().parent / "data" / "leads.json"


async def main() -> None:
    raw_items = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    created = 0
    skipped = 0

    async with SessionLocal() as session:
        repo = LeadRepository(session)
        service = LeadService(repo, PropertyRepository(session))
        for raw in raw_items:
            data = LeadCreate.model_validate(raw)
            if await repo.get_by_email(data.email):
                skipped += 1
                continue
            await service.create_lead(data)
            created += 1
        await session.commit()

    print(f"Leads seeded: {created} created, {skipped} skipped (already present).")


if __name__ == "__main__":
    asyncio.run(main())
