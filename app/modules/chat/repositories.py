import uuid
from datetime import UTC, datetime

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat.models import ChatMessageRecord, ChatSession


class ChatRepository:
    """All SQL for persisted chat sessions and messages lives here."""

    def __init__(self, session: AsyncSession) -> None:
        self.db_session = session

    async def create_session(
        self, title: str, user_id: uuid.UUID | None = None
    ) -> ChatSession:
        chat_session = ChatSession(title=title, user_id=user_id)
        self.db_session.add(chat_session)
        await self.db_session.flush()
        await self.db_session.refresh(chat_session)
        return chat_session

    async def get_session(self, session_id: uuid.UUID) -> ChatSession | None:
        return await self.db_session.get(ChatSession, session_id)

    async def list_sessions_by_user(self, user_id: uuid.UUID) -> list[ChatSession]:
        stmt = (
            select(ChatSession)
            .where(ChatSession.user_id == user_id)
            .order_by(ChatSession.updated_at.desc(), ChatSession.id)
        )
        return list((await self.db_session.scalars(stmt)).all())

    async def touch_session(self, chat_session: ChatSession) -> None:
        chat_session.updated_at = func.now()
        await self.db_session.flush()

    async def delete_session(self, chat_session: ChatSession) -> None:
        await self.db_session.delete(chat_session)
        await self.db_session.flush()

    async def add_message(
        self,
        session_id: uuid.UUID,
        role: str,
        content: str,
        tool_calls: list[str] | None = None,
    ) -> ChatMessageRecord:
        record = ChatMessageRecord(
            session_id=session_id,
            role=role,
            content=content,
            tool_calls=tool_calls or [],
            created_at=datetime.now(UTC),
        )
        self.db_session.add(record)
        await self.db_session.flush()
        await self.db_session.refresh(record)
        return record

    async def list_messages(self, session_id: uuid.UUID) -> list[ChatMessageRecord]:
        role_order = case((ChatMessageRecord.role == "user", 0), else_=1)
        stmt = (
            select(ChatMessageRecord)
            .where(ChatMessageRecord.session_id == session_id)
            .order_by(ChatMessageRecord.created_at.asc(), role_order, ChatMessageRecord.id)
        )
        return list((await self.db_session.scalars(stmt)).all())
