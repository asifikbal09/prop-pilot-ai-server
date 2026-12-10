from app.core.config import get_settings
from app.modules.health.repositories import HealthRepository
from app.modules.health.schemas import AppHealth, DatabaseHealth


class HealthService:
    def __init__(self, repo: HealthRepository) -> None:
        self.repo = repo

    @staticmethod
    def app_health() -> AppHealth:
        return AppHealth(status="ok", app=get_settings().APP_NAME)

    async def database_health(self) -> DatabaseHealth:
        return DatabaseHealth(
            database="connected",
            version=await self.repo.server_version(),
            has_vector=await self.repo.has_extension("vector"),
        )
