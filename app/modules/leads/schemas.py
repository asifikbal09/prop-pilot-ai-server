import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.modules.leads.models import LeadSource, LeadStatus, LeadTier, LeadTimeline
from app.modules.properties.models import ListingType, PropertyType
from app.modules.properties.schemas import PropertyRead


class LeadSortOption(str, enum.Enum):
    NEWEST = "newest"
    SCORE_DESC = "score_desc"
    SCORE_ASC = "score_asc"


class BudgetRangeMixin(BaseModel):
    budget_min_bdt: Decimal | None = Field(
        default=None, ge=0, max_digits=14, decimal_places=2
    )
    budget_max_bdt: Decimal | None = Field(
        default=None, gt=0, max_digits=14, decimal_places=2
    )

    @model_validator(mode="after")
    def validate_budget_range(self) -> Self:
        if (
            self.budget_min_bdt is not None
            and self.budget_max_bdt is not None
            and self.budget_min_bdt > self.budget_max_bdt
        ):
            raise ValueError("budget_min_bdt cannot be greater than budget_max_bdt")
        return self


class LeadInquiryCreate(BudgetRangeMixin):
    """Buyer-submitted inquiry (linked to the authenticated user)."""

    phone: str = Field(default="", max_length=30)
    listing_type: ListingType | None = None
    preferred_type: PropertyType | None = None
    preferred_city: str = Field(default="", max_length=100)
    preferred_area: str = Field(default="", max_length=120)
    min_bedrooms: int | None = Field(default=None, ge=0, le=50)
    timeline: LeadTimeline = LeadTimeline.EXPLORING
    notes: str = Field(default="", max_length=2000)


class LeadCreate(LeadInquiryCreate):
    """Admin-created lead with full contact and pipeline fields."""

    full_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    source: LeadSource = LeadSource.WEB
    status: LeadStatus = LeadStatus.NEW


class LeadUpdate(BudgetRangeMixin):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=30)
    listing_type: ListingType | None = None
    preferred_type: PropertyType | None = None
    preferred_city: str | None = Field(default=None, max_length=100)
    preferred_area: str | None = Field(default=None, max_length=120)
    min_bedrooms: int | None = Field(default=None, ge=0, le=50)
    timeline: LeadTimeline | None = None
    notes: str | None = Field(default=None, max_length=2000)
    source: LeadSource | None = None
    status: LeadStatus | None = None


class LeadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    full_name: str
    email: EmailStr
    phone: str
    listing_type: ListingType | None
    preferred_type: PropertyType | None
    preferred_city: str
    preferred_area: str
    budget_min_bdt: Decimal | None
    budget_max_bdt: Decimal | None
    min_bedrooms: int | None
    timeline: LeadTimeline
    notes: str
    source: LeadSource
    status: LeadStatus
    score: int
    tier: LeadTier
    is_active: bool
    created_at: datetime
    updated_at: datetime


class LeadFilters(BaseModel):
    q: str | None = Field(default=None, max_length=120)
    status: LeadStatus | None = None
    tier: LeadTier | None = None
    source: LeadSource | None = None
    city: str | None = Field(default=None, max_length=100)
    min_score: int | None = Field(default=None, ge=0, le=100)
    sort: LeadSortOption = LeadSortOption.SCORE_DESC
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class LeadPage(BaseModel):
    items: list[LeadRead]
    total: int
    page: int
    page_size: int


class PropertyMatch(BaseModel):
    property: PropertyRead
    match_score: int = Field(ge=0, le=100)
    reasons: list[str]


class LeadMatchesResponse(BaseModel):
    lead_id: uuid.UUID
    lead_score: int
    lead_tier: LeadTier
    matches: list[PropertyMatch]
