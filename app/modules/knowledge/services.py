import logging
import uuid
from collections.abc import Callable
from pathlib import Path

from app.core.exceptions.errors import NotFoundError
from app.integrations.embeddings.client import EmbeddingClient
from app.modules.knowledge.models import KnowledgeChunk
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.schemas import (
    ChunkCreate,
    ChunkFilters,
    ChunkPage,
    ChunkRead,
    ChunkUpdate,
    IngestResult,
    SearchHit,
    SearchMode,
    Source,
)
from app.modules.properties.models import Property

logger = logging.getLogger("uvicorn.error")

RRF_K = 60
POLICIES_FILE = Path(__file__).resolve().parents[3] / "scripts" / "data" / "policies.md"


def to_hit(chunk: KnowledgeChunk, score: float) -> SearchHit:
    return SearchHit(
        source=chunk.source,
        title=chunk.title,
        content=chunk.content,
        score=round(float(score), 4),
    )


def fuse(
    *ranked_lists: list[tuple[KnowledgeChunk, float]],
) -> list[tuple[KnowledgeChunk, float]]:
    """Combine multiple ranked result lists with Reciprocal Rank Fusion (RRF)."""
    chunks: dict[uuid.UUID, KnowledgeChunk] = {}
    scores: dict[uuid.UUID, float] = {}
    for ranked in ranked_lists:
        for rank, (chunk, _) in enumerate(ranked, start=1):
            chunks[chunk.id] = chunk
            scores[chunk.id] = scores.get(chunk.id, 0.0) + 1.0 / (RRF_K + rank)
    ordered = sorted(scores, key=lambda cid: scores[cid], reverse=True)
    return [(chunks[cid], scores[cid]) for cid in ordered]


def parse_markdown_sections(text: str) -> list[tuple[str, str]]:
    """Split a Markdown document into (heading, body) chunks on `## ` headings."""
    sections: list[tuple[str, str]] = []
    for block in text.split("\n## ")[1:]:
        title, _, body = block.partition("\n")
        if title.strip() and body.strip():
            sections.append((title.strip(), body.strip()))
    return sections


def format_property_text(prop: Property) -> str:
    """Format an active property into a rich searchable text summary."""
    amenities = ", ".join(prop.amenities) if prop.amenities else "standard amenities"
    details = ", ".join(
        f"{k.replace('_', ' ')}: {v}" for k, v in prop.extra_details.items()
    )
    parts = [
        f"{prop.property_type.value.title()} for {prop.listing_type.value} in {prop.area}, {prop.city}.",
        f"Price: BDT {prop.price_bdt:,.0f}. Size: {prop.area_sqft} sqft, {prop.bedrooms} bed, {prop.bathrooms} bath.",
        prop.description,
        f"Amenities: {amenities}.",
    ]
    if details:
        parts.append(f"Details: {details}.")
    return " ".join(p for p in parts if p)


class KnowledgeService:
    """Business rules for RAG knowledge chunks, hybrid search, and ingestion."""

    def __init__(self, repo: KnowledgeRepository, embedder: EmbeddingClient) -> None:
        self.repo = repo
        self.embedder = embedder

    async def _get_or_404(self, chunk_id: uuid.UUID) -> KnowledgeChunk:
        chunk = await self.repo.get(chunk_id)
        if chunk is None:
            raise NotFoundError("KnowledgeChunk", str(chunk_id))
        return chunk

    async def search(
        self, query: str, mode: SearchMode, source: Source | None, limit: int
    ) -> list[SearchHit]:
        src = source.value if source else None
        logger.info('[search] mode=%s source=%s query="%s"', mode.value, src or "all", query)

        if mode == SearchMode.KEYWORD:
            results = await self.repo.keyword_search(query, src, limit)
        elif mode == SearchMode.SEMANTIC:
            vector = await self.embedder.embed_query(query)
            results = await self.repo.semantic_search(vector, src, limit)
        else:
            vector = await self.embedder.embed_query(query)
            keyword = await self.repo.keyword_search(query, src, limit * 2)
            semantic = await self.repo.semantic_search(vector, src, limit * 2)
            results = fuse(keyword, semantic)[:limit]

        return [to_hit(chunk, score) for chunk, score in results]

    async def create_chunk(self, data: ChunkCreate) -> ChunkRead:
        vector = await self.embedder.embed_document(data.title, data.content)
        chunk = await self.repo.add(
            KnowledgeChunk(
                source=data.source.value,
                title=data.title.strip(),
                content=data.content.strip(),
                embedding=vector,
            )
        )
        return ChunkRead.model_validate(chunk)

    async def get_chunk(self, chunk_id: uuid.UUID) -> ChunkRead:
        return ChunkRead.model_validate(await self._get_or_404(chunk_id))

    async def list_chunks(self, filters: ChunkFilters) -> ChunkPage:
        src = filters.source.value if filters.source else None
        items, total = await self.repo.list_chunks(src, filters.page, filters.page_size)
        return ChunkPage(
            items=[ChunkRead.model_validate(c) for c in items],
            total=total,
            page=filters.page,
            page_size=filters.page_size,
        )

    async def update_chunk(self, chunk_id: uuid.UUID, data: ChunkUpdate) -> ChunkRead:
        chunk = await self._get_or_404(chunk_id)
        changes = {
            field: value.strip()
            for field, value in data.model_dump(exclude_unset=True).items()
            if value is not None and value.strip() != getattr(chunk, field)
        }
        for field, value in changes.items():
            setattr(chunk, field, value)
        if changes:
            chunk.embedding = await self.embedder.embed_document(
                chunk.title, chunk.content
            )
        return ChunkRead.model_validate(await self.repo.save(chunk))

    async def delete_chunk(self, chunk_id: uuid.UUID) -> None:
        await self.repo.delete(await self._get_or_404(chunk_id))

    async def ingest_all(
        self,
        policies_file: Path = POLICIES_FILE,
        on_item: Callable[[str, str], None] | None = None,
    ) -> IngestResult:
        chunks: list[KnowledgeChunk] = []

        async def embed(source: Source, title: str, content: str) -> None:
            if on_item:
                on_item(source.value, title)
            vector = await self.embedder.embed_document(title, content)
            chunks.append(
                KnowledgeChunk(
                    source=source.value,
                    title=title,
                    content=content,
                    embedding=vector,
                )
            )

        sections = parse_markdown_sections(policies_file.read_text(encoding="utf-8"))
        for title, body in sections:
            await embed(Source.POLICY, title, body)

        properties = await self.repo.active_properties()
        for prop in properties:
            await embed(Source.PROPERTY, prop.title, format_property_text(prop))

        await self.repo.replace_all(chunks)
        return IngestResult(
            policies=len(sections), properties=len(properties), total=len(chunks)
        )
