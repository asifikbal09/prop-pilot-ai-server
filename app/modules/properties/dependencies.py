from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.properties.repositories import PropertyRepository
from app.modules.properties.services import PropertyService


def get_property_service(session: SessionDep) -> PropertyService:
    return PropertyService(PropertyRepository(session))


PropertyServiceDep = Annotated[PropertyService, Depends(get_property_service)]
