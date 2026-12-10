import uuid

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.properties.models import Property
from app.modules.properties.schemas import PropertyFilters, SortOption

SORTS = {
    SortOption.NEWEST: Property.created_at.desc(),
    SortOption.PRICE_ASC: Property.price_bdt.asc(),
    SortOption.PRICE_DESC: Property.price_bdt.desc(),
    SortOption.AREA_DESC: Property.area_sqft.desc(),
}


class PropertyRepository:
    """All SQL for properties lives here."""

    def __init__(self, session: AsyncSession) -> None:
        self.db_session = session

    async def add(self, prop: Property) -> Property:
        self.db_session.add(prop)
        return await self.save(prop)

    async def save(self, prop: Property) -> Property:
        await self.db_session.flush()
        await self.db_session.refresh(prop)
        return prop

    async def get_by_slug(self, slug: str) -> Property | None:
        stmt = select(Property).where(
            Property.slug == slug, Property.is_active.is_(True)
        )
        return await self.db_session.scalar(stmt)

    async def get_by_id(self, property_id: uuid.UUID) -> Property | None:
        stmt = select(Property).where(
            Property.id == property_id, Property.is_active.is_(True)
        )
        return await self.db_session.scalar(stmt)

    async def exists_by_slug(self, slug: str) -> bool:
        """Check across all rows (including archived) to respect the unique slug constraint."""
        stmt = select(Property.id).where(Property.slug == slug)
        return await self.db_session.scalar(stmt) is not None

    async def list_active(self) -> list[Property]:
        stmt = (
            select(Property)
            .where(Property.is_active.is_(True))
            .order_by(Property.created_at.desc(), Property.id)
        )
        return list((await self.db_session.scalars(stmt)).all())

    def _filtered(self, f: PropertyFilters) -> Select[tuple[Property]]:
        stmt = select(Property).where(Property.is_active.is_(True))
        if f.q:
            pattern = f"%{f.q.strip()}%"
            stmt = stmt.where(
                or_(
                    Property.title.ilike(pattern),
                    Property.description.ilike(pattern),
                    Property.area.ilike(pattern),
                    Property.city.ilike(pattern),
                    Property.address.ilike(pattern),
                )
            )
        if f.city:
            stmt = stmt.where(func.lower(Property.city) == f.city.strip().lower())
        if f.area:
            stmt = stmt.where(Property.area.ilike(f"%{f.area.strip()}%"))
        if f.property_type:
            stmt = stmt.where(Property.property_type == f.property_type)
        if f.listing_type:
            stmt = stmt.where(Property.listing_type == f.listing_type)
        if f.status:
            stmt = stmt.where(Property.status == f.status)
        if f.min_price is not None:
            stmt = stmt.where(Property.price_bdt >= f.min_price)
        if f.max_price is not None:
            stmt = stmt.where(Property.price_bdt <= f.max_price)
        if f.min_bedrooms is not None:
            stmt = stmt.where(Property.bedrooms >= f.min_bedrooms)
        return stmt

    async def search(self, f: PropertyFilters) -> tuple[list[Property], int]:
        base = self._filtered(f)
        total = await self.db_session.scalar(
            select(func.count()).select_from(base.subquery())
        )
        stmt = (
            base.order_by(SORTS[f.sort], Property.id)
            .offset((f.page - 1) * f.page_size)
            .limit(f.page_size)
        )
        items = (await self.db_session.scalars(stmt)).all()
        return list(items), total or 0
