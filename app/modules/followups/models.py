import enum
import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimeStampMixin, UUIDMixin
from app.modules.properties.models import _enum_values


class FollowUpChannel(str, enum.Enum):
    EMAIL = "email"
    PHONE = "phone"
    WHATSAPP = "whatsapp"
    SITE_VISIT = "site_visit"


class FollowUpStatus(str, enum.Enum):
    PENDING = "pending"
    SENT = "sent"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class FollowUpTrigger(str, enum.Enum):
    MANUAL = "manual"
    HOT_LEAD = "hot_lead"
    VISIT_REQUEST = "visit_request"
    INACTIVITY = "inactivity"
    AI_ASSISTANT = "ai_assistant"


class FollowUp(Base, UUIDMixin, TimeStampMixin):
    __tablename__ = "followups"

    lead_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("leads.id", ondelete="CASCADE"),
        index=True,
    )
    property_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("properties.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    channel: Mapped[FollowUpChannel] = mapped_column(
        Enum(
            FollowUpChannel,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=FollowUpChannel.EMAIL,
        server_default=FollowUpChannel.EMAIL.value,
        index=True,
    )
    trigger: Mapped[FollowUpTrigger] = mapped_column(
        Enum(
            FollowUpTrigger,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=FollowUpTrigger.MANUAL,
        server_default=FollowUpTrigger.MANUAL.value,
        index=True,
    )
    status: Mapped[FollowUpStatus] = mapped_column(
        Enum(
            FollowUpStatus,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
        ),
        default=FollowUpStatus.PENDING,
        server_default=FollowUpStatus.PENDING.value,
        index=True,
    )
    scheduled_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(200))
    message: Mapped[str] = mapped_column(Text)
    last_error: Mapped[str] = mapped_column(Text, default="", server_default="")
