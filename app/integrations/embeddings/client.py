import logging
import math
import time
from typing import Protocol

import httpx
from google import genai
from google.genai import errors, types

from app.core.exceptions.errors import LLMUnavailableError

logger = logging.getLogger("uvicorn.error")

EMBEDDING_DIM = 768
QUERY_PREFIX = "task: search result | query: "


class Embedder(Protocol):
    async def embed_query(self, question: str) -> list[float]: ...
    async def embed_document(self, title: str, text: str) -> list[float]: ...


def _l2_normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector]


class EmbeddingClient:
    """Async HTTP client for HuggingFace Text Embeddings Inference (TEI)."""

    def __init__(self, base_url: str) -> None:
        self.base_url = base_url

    async def embed(self, text: str) -> list[float]:
        preview = text[:80].replace("\n", " ")
        dots = "..." if len(text) > 80 else ""
        logger.info('[embedding:tei] -> "%s%s"', preview, dots)
        started = time.perf_counter()

        async with httpx.AsyncClient(base_url=self.base_url, timeout=30) as client:
            response = await client.post("/embed", json={"inputs": text})
            response.raise_for_status()
            vector = response.json()[0]

        ms = (time.perf_counter() - started) * 1000
        logger.info("[embedding:tei] <- %d dims in %.0f ms", len(vector), ms)
        return vector

    async def embed_query(self, question: str) -> list[float]:
        return await self.embed(QUERY_PREFIX + question)

    async def embed_document(self, title: str, text: str) -> list[float]:
        return await self.embed(f"title: {title} | text: {text}")


class GeminiEmbeddingClient:
    """Async Google Gemini embedding client (768-dim Matryoshka, ideal for Render)."""

    def __init__(self, api_key: str, model: str = "gemini-embedding-001") -> None:
        self.api_key = api_key
        self.model = model
        self._client: genai.Client | None = None

    def _get_client(self) -> genai.Client:
        if not self.api_key:
            raise LLMUnavailableError(
                "GEMINI_API_KEY is required when EMBEDDINGS_PROVIDER=gemini"
            )
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    async def _embed(
        self, text: str, task_type: str, title: str | None = None
    ) -> list[float]:
        client = self._get_client()
        started = time.perf_counter()
        config = types.EmbedContentConfig(
            task_type=task_type,
            output_dimensionality=EMBEDDING_DIM,
            title=title,
        )
        try:
            response = await client.aio.models.embed_content(
                model=self.model, contents=text, config=config
            )
        except errors.APIError as exc:
            raise LLMUnavailableError(str(exc)) from exc

        vector = _l2_normalize(list(response.embeddings[0].values))
        ms = (time.perf_counter() - started) * 1000
        logger.info("[embedding:gemini] <- %d dims in %.0f ms", len(vector), ms)
        return vector

    async def embed_query(self, question: str) -> list[float]:
        return await self._embed(question, task_type="RETRIEVAL_QUERY")

    async def embed_document(self, title: str, text: str) -> list[float]:
        return await self._embed(text, task_type="RETRIEVAL_DOCUMENT", title=title)
