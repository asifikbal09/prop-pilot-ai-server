import uuid
from datetime import UTC, datetime

from app.core.exceptions.errors import BadRequestError, NotFoundError
from app.integrations.email.base import EmailSender
from app.modules.followups.models import (
    FollowUp,
    FollowUpChannel,
    FollowUpStatus,
    FollowUpTrigger,
)
from app.modules.followups.repositories import FollowUpRepository
from app.modules.followups.schemas import (
    DispatchResult,
    FollowUpCreate,
    FollowUpFilters,
    FollowUpPage,
    FollowUpRead,
    FollowUpUpdate,
)
from app.modules.leads.models import Lead
from app.modules.leads.repositories import LeadRepository
from app.modules.properties.models import Property
from app.modules.properties.repositories import PropertyRepository


def draft_followup_copy(
    lead: Lead, prop: Property | None, trigger: FollowUpTrigger
) -> tuple[str, str]:
    """Generate default personalized subject and message body for a follow-up."""
    if prop is not None:
        subject = f"PropPilot AI: Details & viewing for {prop.title}"
        body = (
            f"Assalamu Alaikum {lead.full_name},\n\n"
            f"Thank you for your interest in {prop.title} ({prop.area}, {prop.city}) "
            f"listed at BDT {prop.price_bdt:,.0f}.\n"
            "Our property advisor is ready to share floor plans or arrange a site visit "
            "at your convenience. Reply to this email with your preferred time.\n\n"
            "Best regards,\nPropPilot AI Team"
        )
        return subject, body

    location = (
        f"{lead.preferred_area}, {lead.preferred_city}".strip(", ")
        or lead.preferred_city
        or "your preferred location"
    )
    if trigger == FollowUpTrigger.HOT_LEAD:
        subject = f"PropPilot AI: Top property matches ready in {location}"
    elif trigger == FollowUpTrigger.VISIT_REQUEST:
        subject = "PropPilot AI: Confirming your property site visit"
    else:
        subject = f"PropPilot AI: Following up on your property search in {location}"

    body = (
        f"Assalamu Alaikum {lead.full_name},\n\n"
        f"We noticed you are looking for a property in {location}. "
        "We have curated matching listings in BDT that fit your requirements.\n"
        "Reply anytime or chat with our PropPilot AI assistant to shortlist options "
        "and schedule a viewing.\n\n"
        "Best regards,\nPropPilot AI Team"
    )
    return subject, body


class FollowUpService:
    """Business rules for follow-up scheduling and automated email dispatch."""

    def __init__(
        self,
        repo: FollowUpRepository,
        lead_repo: LeadRepository,
        property_repo: PropertyRepository,
        email_sender: EmailSender,
    ) -> None:
        self.repo = repo
        self.lead_repo = lead_repo
        self.property_repo = property_repo
        self.email_sender = email_sender

    async def _get_or_404(self, followup_id: uuid.UUID) -> FollowUp:
        followup = await self.repo.get_by_id(followup_id)
        if followup is None:
            raise NotFoundError("FollowUp", str(followup_id))
        return followup

    async def _dispatch_one(self, followup: FollowUp) -> FollowUp:
        lead = await self.lead_repo.get_by_id(followup.lead_id)
        if lead is None:
            followup.status = FollowUpStatus.FAILED
            followup.last_error = "Lead is missing or archived"
            return await self.repo.save(followup)

        try:
            if followup.channel == FollowUpChannel.EMAIL:
                await self.email_sender.send(
                    to_email=lead.email,
                    subject=followup.subject,
                    body=followup.message,
                )
            followup.status = FollowUpStatus.SENT
            followup.sent_at = datetime.now(UTC)
            followup.last_error = ""
        except Exception as exc:
            followup.status = FollowUpStatus.FAILED
            followup.last_error = str(exc)

        return await self.repo.save(followup)

    async def create_followup(self, data: FollowUpCreate) -> FollowUpRead:
        lead = await self.lead_repo.get_by_id(data.lead_id)
        if lead is None:
            raise NotFoundError("Lead", str(data.lead_id))

        prop: Property | None = None
        if data.property_id is not None:
            prop = await self.property_repo.get_by_id(data.property_id)
            if prop is None:
                raise NotFoundError("Property", str(data.property_id))

        default_subject, default_message = draft_followup_copy(lead, prop, data.trigger)
        followup = FollowUp(
            lead_id=lead.id,
            property_id=prop.id if prop else None,
            channel=data.channel,
            trigger=data.trigger,
            status=FollowUpStatus.PENDING,
            scheduled_at=data.scheduled_at or datetime.now(UTC),
            subject=(data.subject or default_subject).strip(),
            message=(data.message or default_message).strip(),
        )
        return FollowUpRead.model_validate(await self.repo.add(followup))

    async def list_followups(self, filters: FollowUpFilters) -> FollowUpPage:
        items, total = await self.repo.search(filters)
        return FollowUpPage(
            items=[FollowUpRead.model_validate(item) for item in items],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def get_followup(self, followup_id: uuid.UUID) -> FollowUpRead:
        return FollowUpRead.model_validate(await self._get_or_404(followup_id))

    async def update_followup(
        self, followup_id: uuid.UUID, data: FollowUpUpdate
    ) -> FollowUpRead:
        followup = await self._get_or_404(followup_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            if value is not None:
                setattr(followup, field, value)
        return FollowUpRead.model_validate(await self.repo.save(followup))

    async def cancel_followup(self, followup_id: uuid.UUID) -> None:
        followup = await self._get_or_404(followup_id)
        followup.status = FollowUpStatus.CANCELLED
        await self.repo.save(followup)

    async def send_now(self, followup_id: uuid.UUID) -> FollowUpRead:
        followup = await self._get_or_404(followup_id)
        if followup.status in (
            FollowUpStatus.SENT,
            FollowUpStatus.COMPLETED,
            FollowUpStatus.CANCELLED,
        ):
            raise BadRequestError(
                f"Cannot dispatch a follow-up with status '{followup.status.value}'"
            )
        dispatched = await self._dispatch_one(followup)
        return FollowUpRead.model_validate(dispatched)

    async def process_due_followups(self, limit: int = 50) -> DispatchResult:
        due_items = await self.repo.list_due(datetime.now(UTC), limit=limit)
        results: list[FollowUpRead] = []
        sent_count = 0
        failed_count = 0

        for item in due_items:
            dispatched = await self._dispatch_one(item)
            if dispatched.status == FollowUpStatus.SENT:
                sent_count += 1
            else:
                failed_count += 1
            results.append(FollowUpRead.model_validate(dispatched))

        return DispatchResult(
            processed=len(results),
            sent=sent_count,
            failed=failed_count,
            items=results,
        )
