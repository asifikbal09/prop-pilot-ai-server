import enum
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin, UUIDMixin


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    return [member.value for member in enum_cls]


class PropertyType(str, enum.Enum):
    APARTMENT = "apartment"
    HOUSE = "house"
    LAND = "land"
    COMMERCIAL = "commercial"


class ListingType(str, enum.Enum):
    SALE = "sale"
    RENT = "rent"


class PropertyStatus(str, enum.Enum):
    AVAILABLE = "available"
    RESERVED = "reserved"
    SOLD = "sold"
    RENTED = "rented"


class Property(Base, UUIDMixin, TimeStampMixin):
    __tablename__ = "properties"
    __table_args__ = (
        CheckConstraint("price_bdt > 0", name="property_price_positive"),
        CheckConstraint("bedrooms >= 0", name="property_bedrooms_non_negative"),
        CheckConstraint("bathrooms >= 0", name="property_bathrooms_non_negative"),
        CheckConstraint("area_sqft > 0", name="property_area_sqft_positive"),
    )

    slug: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str] = mapped_column(Text, default="", server_default="")
    property_type: Mapped[PropertyType] = mapped_column(
        Enum(
            PropertyType,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        index=True,
    )
    listing_type: Mapped[ListingType] = mapped_column(
        Enum(
            ListingType,
            native_enum=False,
            length=10,
            values_callable=_enum_values,
        ),
        index=True,
    )
    price_bdt: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    area: Mapped[str] = mapped_column(String(120), index=True)
    city: Mapped[str] = mapped_column(String(100), index=True)
    address: Mapped[str] = mapped_column(String(255), default="", server_default="")
    bedrooms: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    bathrooms: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    area_sqft: Mapped[int] = mapped_column(Integer)
    amenities: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    image_urls: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    extra_details: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    status: Mapped[PropertyStatus] = mapped_column(
        Enum(
            PropertyStatus,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=PropertyStatus.AVAILABLE,
        server_default=PropertyStatus.AVAILABLE.value,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", index=True
    )
