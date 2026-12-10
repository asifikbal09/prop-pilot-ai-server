import logging
import time

import httpx

logger = logging.getLogger("uvicorn.error")

EMBEDDING_DIM = 768
QUERY_PREFIX = "task: search result | query: "


class EmbeddingClient:
    """Async HTTP client for HuggingFace Text Embeddings Inference (TEI)."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    async def embed(self, text: str) -> list[float]:
        preview = text[:80].replace("\n", " ")
        dots = "..." if len(text) > 80 else ""
        logger.info('[embedding] -> "%s%s"', preview, dots)
        started = time.perf_counter()

        async with httpx.AsyncClient(base_url=self.base_url, timeout=30) as client:
            response = await client.post("/embed", json={"inputs": text})
            response.raise_for_status()
            vector = response.json()[0]

        ms = (time.perf_counter() - started) * 1000
        logger.info("[embedding] <- %d dims in %.0f ms", len(vector), ms)
        return vector

    async def embed_query(self, question: str) -> list[float]:
        return await self.embed(QUERY_PREFIX + question)

    async def embed_document(self, title: str, text: str) -> list[float]:
        return await self.embed(f"title: {title} | text: {text}")
