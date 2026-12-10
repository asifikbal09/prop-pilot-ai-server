from typing import Annotated

from fastapi import Depends

from app.core.config import get_settings
from app.integrations.embeddings.client import EmbeddingClient


def get_embedding_client() -> EmbeddingClient:
    return EmbeddingClient(get_settings().EMBEDDINGS_URL)


EmbeddingClientDep = Annotated[EmbeddingClient, Depends(get_embedding_client)]
