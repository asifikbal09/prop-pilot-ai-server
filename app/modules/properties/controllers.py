from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.properties.dependencies import PropertyServiceDep
from app.modules.properties.schemas import (
    PropertyCreate,
    PropertyFilters,
    PropertyPage,
    PropertyRead,
    PropertyUpdate,
)
from app.modules.users.dependencies import require_admin

router = APIRouter(prefix="/properties", tags=["properties"])


@router.get("", response_model=PropertyPage)
async def list_properties(
    filters: Annotated[PropertyFilters, Query()], service: PropertyServiceDep
) -> PropertyPage:
    return await service.list_properties(filters)


@router.get("/{slug}", response_model=PropertyRead)
async def get_property(slug: str, service: PropertyServiceDep) -> PropertyRead:
    return await service.get_property(slug)


@router.post(
    "",
    response_model=PropertyRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_property(
    data: PropertyCreate, service: PropertyServiceDep
) -> PropertyRead:
    return await service.create_property(data)


@router.patch(
    "/{slug}",
    response_model=PropertyRead,
    dependencies=[Depends(require_admin)],
)
async def update_property(
    slug: str, data: PropertyUpdate, service: PropertyServiceDep
) -> PropertyRead:
    return await service.update_property(slug, data)


@router.delete(
    "/{slug}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
async def archive_property(slug: str, service: PropertyServiceDep) -> None:
    await service.archive_property(slug)
