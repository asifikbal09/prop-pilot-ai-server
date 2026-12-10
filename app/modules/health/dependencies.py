from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.health.repositories import HealthRepository
from app.modules.health.services import HealthService


def get_health_service(session: SessionDep) -> HealthService:
    return HealthService(HealthRepository(session))


HealthServiceDep = Annotated[HealthService, Depends(get_health_service)]
