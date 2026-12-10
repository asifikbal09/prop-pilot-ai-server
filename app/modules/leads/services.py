import uuid
from datetime import UTC, datetime

from app.core.exceptions.errors import BadRequestError, ForbiddenError, NotFoundError
from app.modules.followups.models import (
    FollowUp,
    FollowUpChannel,
    FollowUpStatus,
    FollowUpTrigger,
)
from app.modules.followups.repositories import FollowUpRepository
from app.modules.followups.services import draft_followup_copy
from app.modules.leads.models import Lead, LeadSource, LeadStatus, LeadTier
from app.modules.leads.repositories import LeadRepository
from app.modules.leads.schemas import (
    LeadCreate,
    LeadFilters,
    LeadInquiryCreate,
    LeadMatchesResponse,
    LeadPage,
    LeadRead,
    LeadUpdate,
    PropertyMatch,
)
from app.modules.leads.scoring import calculate_lead_score, rank_property_matches
from app.modules.properties.repositories import PropertyRepository
from app.modules.properties.schemas import PropertyRead
from app.modules.users.models import User


class LeadService:
    """Business rules for leads, scoring, and property matching."""

    def __init__(
        self,
        repo: LeadRepository,
        property_repo: PropertyRepository,
        followup_repo: FollowUpRepository | None = None,
    ) -> None:
        self.repo = repo
        self.property_repo = property_repo
        self.followup_repo = followup_repo

    async def _schedule_hot_lead_followup(self, lead: Lead) -> None:
        if self.followup_repo is None or lead.tier != LeadTier.HOT:
            return
        subject, message = draft_followup_copy(lead, None, FollowUpTrigger.HOT_LEAD)
        await self.followup_repo.add(
            FollowUp(
                lead_id=lead.id,
                channel=FollowUpChannel.EMAIL,
                trigger=FollowUpTrigger.HOT_LEAD,
                status=FollowUpStatus.PENDING,
                scheduled_at=datetime.now(UTC),
                subject=subject,
                message=message,
            )
        )

    @staticmethod
    def _apply_score(lead: Lead) -> None:
        lead.score, lead.tier = calculate_lead_score(lead)

    async def _get_or_404(self, lead_id: uuid.UUID) -> Lead:
        lead = await self.repo.get_by_id(lead_id)
        if lead is None:
            raise NotFoundError("Lead", str(lead_id))
        return lead

    async def _build_matches(self, lead: Lead, limit: int) -> LeadMatchesResponse:
        properties = await self.property_repo.list_active()
        ranked = rank_property_matches(lead, properties, limit=limit)
        return LeadMatchesResponse(
            lead_id=lead.id,
            lead_score=lead.score,
            lead_tier=lead.tier,
            matches=[
                PropertyMatch(
                    property=PropertyRead.model_validate(prop),
                    match_score=score,
                    reasons=reasons,
                )
                for prop, score, reasons in ranked
            ],
        )

    async def create_lead(
        self, data: LeadCreate, user_id: uuid.UUID | None = None
    ) -> LeadRead:
        payload = data.model_dump()
        payload["email"] = payload["email"].lower()
        payload["full_name"] = payload["full_name"].strip()
        lead = Lead(user_id=user_id, **payload)
        self._apply_score(lead)
        saved = await self.repo.add(lead)
        await self._schedule_hot_lead_followup(saved)
        return LeadRead.model_validate(saved)

    async def submit_user_inquiry(
        self, user: User, data: LeadInquiryCreate, source: LeadSource = LeadSource.WEB
    ) -> LeadRead:
        lead = Lead(
            user_id=user.id,
            full_name=user.full_name,
            email=user.email.lower(),
            source=source,
            status=LeadStatus.NEW,
            **data.model_dump(),
        )
        self._apply_score(lead)
        saved = await self.repo.add(lead)
        await self._schedule_hot_lead_followup(saved)
        return LeadRead.model_validate(saved)

    async def list_leads(self, filters: LeadFilters) -> LeadPage:
        items, total = await self.repo.search(filters)
        return LeadPage(
            items=[LeadRead.model_validate(item) for item in items],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def list_my_leads(self, user: User) -> list[LeadRead]:
        items = await self.repo.list_by_user(user.id)
        return [LeadRead.model_validate(item) for item in items]

    async def get_lead(self, lead_id: uuid.UUID) -> LeadRead:
        return LeadRead.model_validate(await self._get_or_404(lead_id))

    async def update_lead(self, lead_id: uuid.UUID, data: LeadUpdate) -> LeadRead:
        lead = await self._get_or_404(lead_id)
        changes = data.model_dump(exclude_unset=True)
        if "email" in changes and changes["email"] is not None:
            changes["email"] = changes["email"].lower()
        if "full_name" in changes and changes["full_name"] is not None:
            changes["full_name"] = changes["full_name"].strip()

        for field, value in changes.items():
            if value is not None:
                setattr(lead, field, value)

        if (
            lead.budget_min_bdt is not None
            and lead.budget_max_bdt is not None
            and lead.budget_min_bdt > lead.budget_max_bdt
        ):
            raise BadRequestError("budget_min_bdt cannot be greater than budget_max_bdt")

        self._apply_score(lead)
        return LeadRead.model_validate(await self.repo.save(lead))

    async def archive_lead(self, lead_id: uuid.UUID) -> None:
        lead = await self._get_or_404(lead_id)
        lead.is_active = False
        await self.repo.save(lead)

    async def match_properties_for_lead(
        self, lead_id: uuid.UUID, limit: int = 5
    ) -> LeadMatchesResponse:
        lead = await self._get_or_404(lead_id)
        return await self._build_matches(lead, limit=limit)

    async def match_properties_for_user(
        self, user: User, lead_id: uuid.UUID, limit: int = 5
    ) -> LeadMatchesResponse:
        lead = await self._get_or_404(lead_id)
        if lead.user_id != user.id:
            raise ForbiddenError("You can only view matches for your own inquiries")
        return await self._build_matches(lead, limit=limit)
