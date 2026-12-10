import hashlib
import math
import re
import uuid

import pytest
from httpx import AsyncClient

from app.integrations.embeddings.client import EMBEDDING_DIM
from app.integrations.embeddings.dependencies import get_embedding_client
from app.main import app
from tests.conftest import bearer
from tests.test_properties import PROPERTIES, sample_property

KNOWLEDGE = "/api/v1/knowledge"


class FakeEmbeddingClient:
    """Deterministic 768-dim hashed token embedder for fast offline pgvector tests."""

    def __init__(self) -> None:
        self.embed_calls = 0

    @staticmethod
    def _vectorize(text: str) -> list[float]:
        vec = [0.0] * EMBEDDING_DIM
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        for tok in tokens:
            idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % EMBEDDING_DIM
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        return [v / norm for v in vec]

    async def embed_query(self, question: str) -> list[float]:
        self.embed_calls += 1
        return self._vectorize(question)

    async def embed_document(self, title: str, text: str) -> list[float]:
        self.embed_calls += 1
        return self._vectorize(f"{title} {text}")


@pytest.fixture
def fake_embedder():
    client = FakeEmbeddingClient()
    app.dependency_overrides[get_embedding_client] = lambda: client
    try:
        yield client
    finally:
        app.dependency_overrides.pop(get_embedding_client, None)


# ---------- CRUD & RBAC ----------


async def test_admin_chunk_crud_and_reembed_on_change(
    client: AsyncClient, admin_token: str, fake_embedder: FakeEmbeddingClient
) -> None:
    headers = bearer(admin_token)
    created = await client.post(
        KNOWLEDGE,
        headers=headers,
        json={
            "source": "policy",
            "title": "Home Loan Policy",
            "content": "DBH and IDLC offer home loans up to 2 crore BDT.",
        },
    )
    assert created.status_code == 201
    chunk = created.json()
    assert fake_embedder.embed_calls == 1

    # Public read
    fetched = await client.get(f"{KNOWLEDGE}/{chunk['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Home Loan Policy"

    # No-op update does NOT re-embed
    noop = await client.put(
        f"{KNOWLEDGE}/{chunk['id']}",
        headers=headers,
        json={"title": "Home Loan Policy"},
    )
    assert noop.status_code == 200
    assert fake_embedder.embed_calls == 1

    # Real content change re-embeds
    updated = await client.put(
        f"{KNOWLEDGE}/{chunk['id']}",
        headers=headers,
        json={"content": "Updated home loan terms with 25-year EMI tenure."},
    )
    assert updated.status_code == 200
    assert fake_embedder.embed_calls == 2

    # Delete -> 204, then 404
    deleted = await client.delete(f"{KNOWLEDGE}/{chunk['id']}", headers=headers)
    assert deleted.status_code == 204
    assert (await client.get(f"{KNOWLEDGE}/{chunk['id']}")).status_code == 404
    assert (await client.get(f"{KNOWLEDGE}/{uuid.uuid4()}")).status_code == 404


async def test_knowledge_writes_require_admin(
    client: AsyncClient, user_token: str, fake_embedder: FakeEmbeddingClient
) -> None:
    payload = {
        "source": "policy",
        "title": "Test Policy",
        "content": "Some policy content long enough to validate.",
    }
    assert (await client.post(KNOWLEDGE, json=payload)).status_code == 401
    assert (await client.post(f"{KNOWLEDGE}/ingest")).status_code == 401

    headers = bearer(user_token)
    assert (await client.post(KNOWLEDGE, headers=headers, json=payload)).status_code == 403
    assert (
        await client.post(f"{KNOWLEDGE}/ingest", headers=headers)
    ).status_code == 403
    assert (
        await client.delete(f"{KNOWLEDGE}/{uuid.uuid4()}", headers=headers)
    ).status_code == 403


# ---------- keyword, semantic, hybrid search & ingest ----------


async def test_ingest_and_search_modes_with_source_filter(
    client: AsyncClient, admin_token: str, fake_embedder: FakeEmbeddingClient
) -> None:
    headers = bearer(admin_token)

    # Seed one active property so ingest indexes both policies and properties
    prop_res = await client.post(
        PROPERTIES,
        headers=headers,
        json=sample_property(
            slug="uttara-metro-flat",
            title="Uttara Metro 3-Bed Flat",
            area="Uttara",
            description="Walking distance to Uttara North Metro station with Titas gas.",
        ),
    )
    assert prop_res.status_code == 201

    ingest_res = await client.post(f"{KNOWLEDGE}/ingest", headers=headers)
    assert ingest_res.status_code == 200
    summary = ingest_res.json()
    assert summary["policies"] == 9
    assert summary["properties"] == 1
    assert summary["total"] == 10

    # List with source filter
    prop_chunks = (
        await client.get(KNOWLEDGE, params={"source": "property"})
    ).json()
    assert prop_chunks["total"] == 1
    assert prop_chunks["items"][0]["title"] == "Uttara Metro 3-Bed Flat"

    # Keyword search on policy
    kw = (
        await client.get(
            f"{KNOWLEDGE}/search",
            params={"q": "RAJUK mutation", "mode": "keyword", "source": "policy"},
        )
    ).json()
    assert len(kw) >= 1
    assert all(h["source"] == "policy" for h in kw)

    # Semantic pgvector search
    sem = (
        await client.get(
            f"{KNOWLEDGE}/search",
            params={"q": "home loans EMI DBH IDLC", "mode": "semantic", "source": "policy"},
        )
    ).json()
    assert len(sem) >= 1
    assert "Home Loans" in sem[0]["title"]

    # Hybrid RRF search on property
    hyb = (
        await client.get(
            f"{KNOWLEDGE}/search",
            params={"q": "Uttara Metro Titas gas", "mode": "hybrid", "source": "property"},
        )
    ).json()
    assert len(hyb) == 1
    assert hyb[0]["title"] == "Uttara Metro 3-Bed Flat"

    # Unrelated query returns empty list (supports "says so when nothing relevant found")
    empty = (
        await client.get(
            f"{KNOWLEDGE}/search",
            params={"q": "quantum astrophysics nebula", "mode": "hybrid"},
        )
    ).json()
    assert empty == []
