import uuid

from fastapi import APIRouter, status

from app.modules.chat.dependencies import ChatServiceDep
from app.modules.chat.schemas import (
    AssistantResponse,
    ChatSessionDetail,
    ChatSessionRead,
    ConversationRequest,
)
from app.modules.users.dependencies import CurrentUserDep, OptionalUserDep

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=AssistantResponse)
async def chat(
    data: ConversationRequest,
    service: ChatServiceDep,
    user: OptionalUserDep,
) -> AssistantResponse:
    return await service.reply(data, user=user)


@router.get("/sessions", response_model=list[ChatSessionRead])
async def list_sessions(
    user: CurrentUserDep, service: ChatServiceDep
) -> list[ChatSessionRead]:
    return await service.list_my_sessions(user)


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
async def get_session(
    session_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep
) -> ChatSessionDetail:
    return await service.get_session_history(session_id, user)


@router.delete(
    "/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_session(
    session_id: uuid.UUID, user: CurrentUserDep, service: ChatServiceDep
) -> None:
    await service.delete_session(session_id, user)
