import enum
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.modules.properties.models import ListingType, PropertyStatus, PropertyType

SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"


class SortOption(str, enum.Enum):
    NEWEST = "newest"
    PRICE_ASC = "price_asc"
    PRICE_DESC = "price_desc"
    AREA_DESC = "area_desc"


class PropertyBase(BaseModel):
    title: str = Field(min_length=3, max_length=255)
    description: str = Field(default="", max_length=5000)
    property_type: PropertyType
    listing_type: ListingType
    price_bdt: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    area: str = Field(min_length=2, max_length=120)
    city: str = Field(min_length=2, max_length=100)
    address: str = Field(default="", max_length=255)
    bedrooms: int = Field(default=0, ge=0, le=50)
    bathrooms: int = Field(default=0, ge=0, le=50)
    area_sqft: int = Field(gt=0, le=1_000_000)
    amenities: list[str] = Field(default_factory=list)
    image_urls: list[str] = Field(default_factory=list)
    extra_details: dict[str, Any] = Field(default_factory=dict)
    status: PropertyStatus = PropertyStatus.AVAILABLE


class PropertyCreate(PropertyBase):
    slug: str = Field(min_length=3, max_length=255, pattern=SLUG_PATTERN)


class PropertyUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=3, max_length=255)
    description: str | None = Field(default=None, max_length=5000)
    property_type: PropertyType | None = None
    listing_type: ListingType | None = None
    price_bdt: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    area: str | None = Field(default=None, min_length=2, max_length=120)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    address: str | None = Field(default=None, max_length=255)
    bedrooms: int | None = Field(default=None, ge=0, le=50)
    bathrooms: int | None = Field(default=None, ge=0, le=50)
    area_sqft: int | None = Field(default=None, gt=0, le=1_000_000)
    amenities: list[str] | None = None
    image_urls: list[str] | None = None
    extra_details: dict[str, Any] | None = None
    status: PropertyStatus | None = None


class PropertyRead(PropertyBase):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime


class PropertyFilters(BaseModel):
    q: str | None = Field(default=None, max_length=120)
    city: str | None = Field(default=None, max_length=100)
    area: str | None = Field(default=None, max_length=120)
    property_type: PropertyType | None = None
    listing_type: ListingType | None = None
    status: PropertyStatus | None = None
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    min_bedrooms: int | None = Field(default=None, ge=0)
    sort: SortOption = SortOption.NEWEST
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @model_validator(mode="after")
    def validate_price_range(self) -> Self:
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price cannot be greater than max_price")
        return self


class PropertyPage(BaseModel):
    items: list[PropertyRead]
    total: int
    page: int
    page_size: int
