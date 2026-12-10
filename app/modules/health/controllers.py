from fastapi import APIRouter

from app.modules.health.dependencies import HealthServiceDep
from app.modules.health.schemas import AppHealth, DatabaseHealth
from app.modules.health.services import HealthService

router = APIRouter(prefix="/health", tags=["health"])


@router.get("", response_model=AppHealth)
async def health() -> AppHealth:
    return HealthService.app_health()


@router.get("/db", response_model=DatabaseHealth)
async def health_db(service: HealthServiceDep) -> DatabaseHealth:
    return await service.database_health()
