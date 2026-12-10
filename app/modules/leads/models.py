import enum
import uuid
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin, UUIDMixin
from app.modules.properties.models import ListingType, PropertyType, _enum_values


class LeadStatus(str, enum.Enum):
    NEW = "new"
    CONTACTED = "contacted"
    QUALIFIED = "qualified"
    VISIT_SCHEDULED = "visit_scheduled"
    CLOSED = "closed"
    LOST = "lost"


class LeadTier(str, enum.Enum):
    COLD = "cold"
    WARM = "warm"
    HOT = "hot"


class LeadTimeline(str, enum.Enum):
    IMMEDIATE = "immediate"
    WITHIN_3_MONTHS = "within_3_months"
    WITHIN_6_MONTHS = "within_6_months"
    EXPLORING = "exploring"


class LeadSource(str, enum.Enum):
    WEB = "web"
    AI_CHAT = "ai_chat"
    PHONE = "phone"
    REFERRAL = "referral"
    WALK_IN = "walk_in"


class Lead(Base, UUIDMixin, TimeStampMixin):
    __tablename__ = "leads"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="lead_score_range"),
        CheckConstraint(
            "budget_min_bdt IS NULL OR budget_min_bdt >= 0",
            name="lead_budget_min_non_negative",
        ),
        CheckConstraint(
            "budget_max_bdt IS NULL OR budget_max_bdt > 0",
            name="lead_budget_max_positive",
        ),
        CheckConstraint(
            "min_bedrooms IS NULL OR min_bedrooms >= 0",
            name="lead_min_bedrooms_non_negative",
        ),
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(255), index=True)
    phone: Mapped[str] = mapped_column(String(30), default="", server_default="")

    listing_type: Mapped[ListingType | None] = mapped_column(
        Enum(
            ListingType,
            native_enum=False,
            length=10,
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    preferred_type: Mapped[PropertyType | None] = mapped_column(
        Enum(
            PropertyType,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        nullable=True,
    )
    preferred_city: Mapped[str] = mapped_column(
        String(100), default="", server_default="", index=True
    )
    preferred_area: Mapped[str] = mapped_column(
        String(120), default="", server_default=""
    )
    budget_min_bdt: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    budget_max_bdt: Mapped[Decimal | None] = mapped_column(
        Numeric(14, 2), nullable=True
    )
    min_bedrooms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timeline: Mapped[LeadTimeline] = mapped_column(
        Enum(
            LeadTimeline,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=LeadTimeline.EXPLORING,
        server_default=LeadTimeline.EXPLORING.value,
    )
    notes: Mapped[str] = mapped_column(Text, default="", server_default="")

    source: Mapped[LeadSource] = mapped_column(
        Enum(
            LeadSource,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=LeadSource.WEB,
        server_default=LeadSource.WEB.value,
        index=True,
    )
    status: Mapped[LeadStatus] = mapped_column(
        Enum(
            LeadStatus,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=LeadStatus.NEW,
        server_default=LeadStatus.NEW.value,
        index=True,
    )
    score: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", index=True
    )
    tier: Mapped[LeadTier] = mapped_column(
        Enum(
            LeadTier,
            native_enum=False,
            length=10,
            values_callable=_enum_values,
        ),
        default=LeadTier.COLD,
        server_default=LeadTier.COLD.value,
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="true", index=True
    )
