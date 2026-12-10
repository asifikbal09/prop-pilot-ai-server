from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class HealthRepository:
    """Database probes used by the health checks."""

    def __init__(self, session: AsyncSession) -> None:
        self.db_session = session

    async def server_version(self) -> str:
        return await self.db_session.scalar(text("SHOW server_version"))

    async def has_extension(self, name: str) -> bool:
        found = await self.db_session.scalar(
            text("SELECT 1 FROM pg_extension WHERE extname = :name"), {"name": name}
        )
        return found is not None
