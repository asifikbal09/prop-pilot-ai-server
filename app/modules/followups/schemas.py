import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.modules.followups.models import (
    FollowUpChannel,
    FollowUpStatus,
    FollowUpTrigger,
)


class FollowUpCreate(BaseModel):
    lead_id: uuid.UUID
    property_id: uuid.UUID | None = None
    channel: FollowUpChannel = FollowUpChannel.EMAIL
    trigger: FollowUpTrigger = FollowUpTrigger.MANUAL
    scheduled_at: datetime | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=200)
    message: str | None = Field(default=None, min_length=5, max_length=4000)


class FollowUpUpdate(BaseModel):
    channel: FollowUpChannel | None = None
    status: FollowUpStatus | None = None
    scheduled_at: datetime | None = None
    subject: str | None = Field(default=None, min_length=3, max_length=200)
    message: str | None = Field(default=None, min_length=5, max_length=4000)


class FollowUpRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    lead_id: uuid.UUID
    property_id: uuid.UUID | None
    channel: FollowUpChannel
    trigger: FollowUpTrigger
    status: FollowUpStatus
    scheduled_at: datetime
    sent_at: datetime | None
    subject: str
    message: str
    last_error: str
    created_at: datetime
    updated_at: datetime


class FollowUpFilters(BaseModel):
    lead_id: uuid.UUID | None = None
    status: FollowUpStatus | None = None
    channel: FollowUpChannel | None = None
    trigger: FollowUpTrigger | None = None
    due_only: bool = False
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class FollowUpPage(BaseModel):
    items: list[FollowUpRead]
    total: int
    page: int
    page_size: int


class DispatchResult(BaseModel):
    processed: int
    sent: int
    failed: int
    items: list[FollowUpRead]
