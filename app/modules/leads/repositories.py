import uuid

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.leads.models import Lead
from app.modules.leads.schemas import LeadFilters, LeadSortOption

SORTS = {
    LeadSortOption.NEWEST: Lead.created_at.desc(),
    LeadSortOption.SCORE_DESC: Lead.score.desc(),
    LeadSortOption.SCORE_ASC: Lead.score.asc(),
}


class LeadRepository:
    """All SQL for leads lives here."""

    def __init__(self, session: AsyncSession) -> None:
        self.db_session = session

    async def add(self, lead: Lead) -> Lead:
        self.db_session.add(lead)
        return await self.save(lead)

    async def save(self, lead: Lead) -> Lead:
        await self.db_session.flush()
        await self.db_session.refresh(lead)
        return lead

    async def get_by_id(self, lead_id: uuid.UUID) -> Lead | None:
        stmt = select(Lead).where(Lead.id == lead_id, Lead.is_active.is_(True))
        return await self.db_session.scalar(stmt)

    async def get_by_email(self, email: str) -> Lead | None:
        stmt = (
            select(Lead)
            .where(Lead.email == email.lower(), Lead.is_active.is_(True))
            .order_by(Lead.created_at.desc())
        )
        return await self.db_session.scalar(stmt)

    async def list_by_user(self, user_id: uuid.UUID) -> list[Lead]:
        stmt = (
            select(Lead)
            .where(Lead.user_id == user_id, Lead.is_active.is_(True))
            .order_by(Lead.created_at.desc(), Lead.id)
        )
        return list((await self.db_session.scalars(stmt)).all())

    def _filtered(self, f: LeadFilters) -> Select[tuple[Lead]]:
        stmt = select(Lead).where(Lead.is_active.is_(True))
        if f.q:
            pattern = f"%{f.q.strip()}%"
            stmt = stmt.where(
                or_(
                    Lead.full_name.ilike(pattern),
                    Lead.email.ilike(pattern),
                    Lead.phone.ilike(pattern),
                    Lead.preferred_area.ilike(pattern),
                    Lead.preferred_city.ilike(pattern),
                )
            )
        if f.status:
            stmt = stmt.where(Lead.status == f.status)
        if f.tier:
            stmt = stmt.where(Lead.tier == f.tier)
        if f.source:
            stmt = stmt.where(Lead.source == f.source)
        if f.city:
            stmt = stmt.where(
                func.lower(Lead.preferred_city) == f.city.strip().lower()
            )
        if f.min_score is not None:
            stmt = stmt.where(Lead.score >= f.min_score)
        return stmt

    async def search(self, f: LeadFilters) -> tuple[list[Lead], int]:
        base = self._filtered(f)
        total = await self.db_session.scalar(
            select(func.count()).select_from(base.subquery())
        )
        stmt = (
            base.order_by(SORTS[f.sort], Lead.created_at.desc(), Lead.id)
            .offset((f.page - 1) * f.page_size)
            .limit(f.page_size)
        )
        items = (await self.db_session.scalars(stmt)).all()
        return list(items), total or 0
