from app.core.exceptions.errors import ConflictError, NotFoundError
from app.modules.properties.models import Property
from app.modules.properties.repositories import PropertyRepository
from app.modules.properties.schemas import (
    PropertyCreate,
    PropertyFilters,
    PropertyPage,
    PropertyRead,
    PropertyUpdate,
)


class PropertyService:
    """Business rules for properties."""

    def __init__(self, repo: PropertyRepository) -> None:
        self.repo = repo

    async def _get_or_404(self, slug: str) -> Property:
        prop = await self.repo.get_by_slug(slug)
        if prop is None:
            raise NotFoundError("Property", slug)
        return prop

    async def list_properties(self, filters: PropertyFilters) -> PropertyPage:
        items, total = await self.repo.search(filters)
        return PropertyPage(
            items=[PropertyRead.model_validate(item) for item in items],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def get_property(self, slug: str) -> PropertyRead:
        return PropertyRead.model_validate(await self._get_or_404(slug))

    async def create_property(self, data: PropertyCreate) -> PropertyRead:
        if await self.repo.exists_by_slug(data.slug):
            raise ConflictError("Property", data.slug)
        prop = Property(**data.model_dump())
        return PropertyRead.model_validate(await self.repo.add(prop))

    async def update_property(self, slug: str, data: PropertyUpdate) -> PropertyRead:
        prop = await self._get_or_404(slug)
        changes = data.model_dump(exclude_unset=True)
        for field, value in changes.items():
            if value is not None:
                setattr(prop, field, value)
        return PropertyRead.model_validate(await self.repo.save(prop))

    async def archive_property(self, slug: str) -> None:
        prop = await self._get_or_404(slug)
        prop.is_active = False
        await self.repo.save(prop)
