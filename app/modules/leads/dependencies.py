from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.modules.followups.repositories import FollowUpRepository
from app.modules.leads.repositories import LeadRepository
from app.modules.leads.services import LeadService
from app.modules.properties.repositories import PropertyRepository


def get_lead_service(session: SessionDep) -> LeadService:
    return LeadService(
        LeadRepository(session),
        PropertyRepository(session),
        FollowUpRepository(session),
    )


LeadServiceDep = Annotated[LeadService, Depends(get_lead_service)]
