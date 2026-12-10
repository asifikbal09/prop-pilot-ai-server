from typing import Annotated

from fastapi import Depends

from app.db.session import SessionDep
from app.integrations.llm.dependencies import LLMDep
from app.modules.chat.repositories import ChatRepository
from app.modules.chat.services import ChatService
from app.modules.chat.tools import ToolServices
from app.modules.followups.dependencies import FollowUpServiceDep
from app.modules.knowledge.dependencies import KnowledgeServiceDep
from app.modules.leads.dependencies import LeadServiceDep
from app.modules.properties.dependencies import PropertyServiceDep


def get_chat_service(
    session: SessionDep,
    llm: LLMDep,
    properties: PropertyServiceDep,
    leads: LeadServiceDep,
    followups: FollowUpServiceDep,
    knowledge: KnowledgeServiceDep,
) -> ChatService:
    return ChatService(
        llm=llm,
        chat_repo=ChatRepository(session),
        tool_services=ToolServices(
            properties=properties,
            leads=leads,
            followups=followups,
            knowledge=knowledge,
        ),
    )


ChatServiceDep = Annotated[ChatService, Depends(get_chat_service)]
