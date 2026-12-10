import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.modules.followups.dependencies import FollowUpServiceDep
from app.modules.followups.schemas import (
    DispatchResult,
    FollowUpCreate,
    FollowUpFilters,
    FollowUpPage,
    FollowUpRead,
    FollowUpUpdate,
)
from app.modules.users.dependencies import require_admin

router = APIRouter(
    prefix="/followups",
    tags=["followups"],
    dependencies=[Depends(require_admin)],
)


@router.get("", response_model=FollowUpPage)
async def list_followups(
    filters: Annotated[FollowUpFilters, Query()], service: FollowUpServiceDep
) -> FollowUpPage:
    return await service.list_followups(filters)


@router.post("", response_model=FollowUpRead, status_code=status.HTTP_201_CREATED)
async def create_followup(
    data: FollowUpCreate, service: FollowUpServiceDep
) -> FollowUpRead:
    return await service.create_followup(data)


@router.post("/process-due", response_model=DispatchResult)
async def process_due_followups(
    service: FollowUpServiceDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> DispatchResult:
    return await service.process_due_followups(limit=limit)


@router.get("/{followup_id}", response_model=FollowUpRead)
async def get_followup(
    followup_id: uuid.UUID, service: FollowUpServiceDep
) -> FollowUpRead:
    return await service.get_followup(followup_id)


@router.patch("/{followup_id}", response_model=FollowUpRead)
async def update_followup(
    followup_id: uuid.UUID, data: FollowUpUpdate, service: FollowUpServiceDep
) -> FollowUpRead:
    return await service.update_followup(followup_id, data)


@router.delete("/{followup_id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_followup(
    followup_id: uuid.UUID, service: FollowUpServiceDep
) -> None:
    await service.cancel_followup(followup_id)


@router.post("/{followup_id}/send", response_model=FollowUpRead)
async def send_followup_now(
    followup_id: uuid.UUID, service: FollowUpServiceDep
) -> FollowUpRead:
    return await service.send_now(followup_id)
