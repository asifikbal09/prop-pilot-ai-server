import uuid
from typing import Any

from app.core.exceptions.errors import ForbiddenError, NotFoundError
from app.integrations.llm.base import ChatMessage, LLMProvider
from app.modules.chat.models import ChatSession
from app.modules.chat.prompts import ASSISTANT_PROMPT
from app.modules.chat.repositories import ChatRepository
from app.modules.chat.schemas import (
    AssistantResponse,
    ChatMessageRead,
    ChatSessionDetail,
    ChatSessionRead,
    ConversationRequest,
)
from app.modules.chat.tools import TOOLS, ToolServices, execute_tool
from app.modules.users.models import Role, User


def _session_title(first_message: str) -> str:
    clean = " ".join(first_message.strip().split())
    return clean[:80] if len(clean) <= 80 else clean[:77] + "..."


class ChatService:
    """Orchestrates persisted multi-turn conversations and AI tool execution."""

    def __init__(
        self,
        llm: LLMProvider,
        chat_repo: ChatRepository,
        tool_services: ToolServices,
    ) -> None:
        self.llm = llm
        self.chat_repo = chat_repo
        self.tool_services = tool_services

    async def _get_owned_session(
        self, session_id: uuid.UUID, user: User | None
    ) -> ChatSession:
        chat_session = await self.chat_repo.get_session(session_id)
        if chat_session is None:
            raise NotFoundError("ChatSession", str(session_id))
        if chat_session.user_id is not None:
            if user is None or (
                chat_session.user_id != user.id and user.role != Role.ADMIN
            ):
                raise ForbiddenError("You do not have access to this chat session")
        return chat_session

    async def reply(
        self, data: ConversationRequest, user: User | None = None
    ) -> AssistantResponse:
        if data.session_id is not None:
            chat_session = await self._get_owned_session(data.session_id, user)
            stored = await self.chat_repo.list_messages(chat_session.id)
            history = [
                ChatMessage(role=m.role, content=m.content) for m in stored[-20:]
            ]
        else:
            chat_session = await self.chat_repo.create_session(
                title=_session_title(data.content),
                user_id=user.id if user else None,
            )
            history = list(data.history)

        messages = [*history, ChatMessage(role="user", content=data.content)]
        self.tool_services.user_id = user.id if user else None

        async def run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
            return await execute_tool(self.tool_services, name, args)

        result = await self.llm.chat_with_tools(
            system=ASSISTANT_PROMPT,
            messages=messages,
            tools=TOOLS,
            run_tool=run_tool,
        )

        await self.chat_repo.add_message(chat_session.id, "user", data.content)
        await self.chat_repo.add_message(
            chat_session.id, "assistant", result.text, result.tool_calls
        )
        await self.chat_repo.touch_session(chat_session)

        return AssistantResponse(
            session_id=chat_session.id,
            reply=result.text,
            tool_calls=result.tool_calls,
        )

    async def list_my_sessions(self, user: User) -> list[ChatSessionRead]:
        sessions = await self.chat_repo.list_sessions_by_user(user.id)
        return [ChatSessionRead.model_validate(s) for s in sessions]

    async def get_session_history(
        self, session_id: uuid.UUID, user: User
    ) -> ChatSessionDetail:
        chat_session = await self._get_owned_session(session_id, user)
        messages = await self.chat_repo.list_messages(chat_session.id)
        return ChatSessionDetail(
            id=chat_session.id,
            title=chat_session.title,
            created_at=chat_session.created_at,
            updated_at=chat_session.updated_at,
            messages=[ChatMessageRead.model_validate(m) for m in messages],
        )

    async def delete_session(self, session_id: uuid.UUID, user: User) -> None:
        chat_session = await self._get_owned_session(session_id, user)
        await self.chat_repo.delete_session(chat_session)
