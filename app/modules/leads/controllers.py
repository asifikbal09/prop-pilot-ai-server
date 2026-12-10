import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.leads.dependencies import LeadServiceDep
from app.modules.leads.schemas import (
    LeadCreate,
    LeadFilters,
    LeadInquiryCreate,
    LeadMatchesResponse,
    LeadPage,
    LeadRead,
    LeadUpdate,
)
from app.modules.users.dependencies import CurrentUserDep, require_admin

router = APIRouter(prefix="/leads", tags=["leads"])


# ---------- Authenticated buyer / user endpoints ----------


@router.post(
    "/inquiry",
    response_model=LeadRead,
    status_code=status.HTTP_201_CREATED,
)
async def submit_inquiry(
    data: LeadInquiryCreate, user: CurrentUserDep, service: LeadServiceDep
) -> LeadRead:
    return await service.submit_user_inquiry(user, data)


@router.get("/me", response_model=list[LeadRead])
async def list_my_leads(
    user: CurrentUserDep, service: LeadServiceDep
) -> list[LeadRead]:
    return await service.list_my_leads(user)


@router.get("/me/{lead_id}/matches", response_model=LeadMatchesResponse)
async def match_my_lead(
    lead_id: uuid.UUID,
    user: CurrentUserDep,
    service: LeadServiceDep,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> LeadMatchesResponse:
    return await service.match_properties_for_user(user, lead_id, limit=limit)


# ---------- Admin CRM endpoints ----------


@router.get("", response_model=LeadPage, dependencies=[Depends(require_admin)])
async def list_leads(
    filters: Annotated[LeadFilters, Query()], service: LeadServiceDep
) -> LeadPage:
    return await service.list_leads(filters)


@router.post(
    "",
    response_model=LeadRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin)],
)
async def create_lead(data: LeadCreate, service: LeadServiceDep) -> LeadRead:
    return await service.create_lead(data)


@router.get(
    "/{lead_id}",
    response_model=LeadRead,
    dependencies=[Depends(require_admin)],
)
async def get_lead(lead_id: uuid.UUID, service: LeadServiceDep) -> LeadRead:
    return await service.get_lead(lead_id)


@router.patch(
    "/{lead_id}",
    response_model=LeadRead,
    dependencies=[Depends(require_admin)],
)
async def update_lead(
    lead_id: uuid.UUID, data: LeadUpdate, service: LeadServiceDep
) -> LeadRead:
    return await service.update_lead(lead_id, data)


@router.delete(
    "/{lead_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin)],
)
async def archive_lead(lead_id: uuid.UUID, service: LeadServiceDep) -> None:
    await service.archive_lead(lead_id)


@router.get(
    "/{lead_id}/matches",
    response_model=LeadMatchesResponse,
    dependencies=[Depends(require_admin)],
)
async def match_lead_properties(
    lead_id: uuid.UUID,
    service: LeadServiceDep,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> LeadMatchesResponse:
    return await service.match_properties_for_lead(lead_id, limit=limit)
