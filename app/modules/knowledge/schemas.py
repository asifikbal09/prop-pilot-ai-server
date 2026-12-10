import enum
import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class Source(str, enum.Enum):
    POLICY = "policy"
    PROPERTY = "property"


class SearchMode(str, enum.Enum):
    KEYWORD = "keyword"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


class ChunkCreate(BaseModel):
    source: Source = Source.POLICY
    title: str = Field(min_length=2, max_length=255)
    content: str = Field(min_length=10, max_length=10_000)


class ChunkUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=255)
    content: str | None = Field(default=None, min_length=10, max_length=10_000)


class ChunkRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: str
    title: str
    content: str
    created_at: datetime
    updated_at: datetime


class ChunkFilters(BaseModel):
    source: Source | None = None
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)


class ChunkPage(BaseModel):
    items: list[ChunkRead]
    total: int
    page: int
    page_size: int


class SearchHit(BaseModel):
    source: str
    title: str
    content: str
    score: float


class IngestResult(BaseModel):
    policies: int
    properties: int
    total: int
