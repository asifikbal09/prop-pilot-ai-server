from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.integrations.embeddings.client import (
    Embedder,
    EmbeddingClient,
    GeminiEmbeddingClient,
)


def get_embedding_client() -> Embedder:
    settings = get_settings()
    if settings.EMBEDDINGS_PROVIDER == "gemini":
        return GeminiEmbeddingClient(
            api_key=settings.GEMINI_API_KEY.get_secret_value(),
            model=settings.GEMINI_EMBEDDING_MODEL,
        )
    return EmbeddingClient(settings.EMBEDDINGS_URL)


EmbeddingClientDep = Annotated[Embedder, Depends(get_embedding_client)]
