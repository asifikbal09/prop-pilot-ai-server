import uuid
from datetime import UTC, datetime

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.followups.models import FollowUp, FollowUpStatus
from app.modules.followups.schemas import FollowUpFilters


class FollowUpRepository:
    """All SQL for follow-ups lives here."""

    def __init__(self, session: AsyncSession) -> None:
        self.db_session = session

    async def add(self, followup: FollowUp) -> FollowUp:
        self.db_session.add(followup)
        return await self.save(followup)

    async def save(self, followup: FollowUp) -> FollowUp:
        await self.db_session.flush()
        await self.db_session.refresh(followup)
        return followup

    async def get_by_id(self, followup_id: uuid.UUID) -> FollowUp | None:
        return await self.db_session.get(FollowUp, followup_id)

    async def list_due(self, now: datetime, limit: int = 50) -> list[FollowUp]:
        stmt = (
            select(FollowUp)
            .where(
                FollowUp.status == FollowUpStatus.PENDING,
                FollowUp.scheduled_at <= now,
            )
            .order_by(FollowUp.scheduled_at.asc(), FollowUp.id)
            .limit(limit)
        )
        return list((await self.db_session.scalars(stmt)).all())

    def _filtered(self, f: FollowUpFilters) -> Select[tuple[FollowUp]]:
        stmt = select(FollowUp)
        if f.lead_id is not None:
            stmt = stmt.where(FollowUp.lead_id == f.lead_id)
        if f.status is not None:
            stmt = stmt.where(FollowUp.status == f.status)
        if f.channel is not None:
            stmt = stmt.where(FollowUp.channel == f.channel)
        if f.trigger is not None:
            stmt = stmt.where(FollowUp.trigger == f.trigger)
        if f.due_only:
            stmt = stmt.where(
                FollowUp.status == FollowUpStatus.PENDING,
                FollowUp.scheduled_at <= datetime.now(UTC),
            )
        return stmt

    async def search(self, f: FollowUpFilters) -> tuple[list[FollowUp], int]:
        base = self._filtered(f)
        total = await self.db_session.scalar(
            select(func.count()).select_from(base.subquery())
        )
        stmt = (
            base.order_by(FollowUp.scheduled_at.asc(), FollowUp.id)
            .offset((f.page - 1) * f.page_size)
            .limit(f.page_size)
        )
        items = (await self.db_session.scalars(stmt)).all()
        return list(items), total or 0
