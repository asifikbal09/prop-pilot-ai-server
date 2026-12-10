import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.integrations.llm.base import ChatMessage


class ConversationRequest(BaseModel):
    content: str = Field(min_length=1, max_length=2000)
    session_id: uuid.UUID | None = None
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class AssistantResponse(BaseModel):
    session_id: uuid.UUID
    reply: str
    tool_calls: list[str] = Field(default_factory=list)


class ChatMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    role: str
    content: str
    tool_calls: list[str]
    created_at: datetime


class ChatSessionRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ChatSessionDetail(ChatSessionRead):
    messages: list[ChatMessageRead]
