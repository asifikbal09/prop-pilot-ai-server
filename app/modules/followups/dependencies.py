from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.email.dependencies import EmailSenderDep
from app.modules.followups.repositories import FollowUpRepository
from app.modules.followups.services import FollowUpService
from app.modules.leads.repositories import LeadRepository
from app.modules.properties.repositories import PropertyRepository


def get_followup_service(
    session: SessionDep, email_sender: EmailSenderDep
) -> FollowUpService:
    return FollowUpService(
        FollowUpRepository(session),
        LeadRepository(session),
        PropertyRepository(session),
        email_sender,
    )


FollowUpServiceDep = Annotated[FollowUpService, Depends(get_followup_service)]
