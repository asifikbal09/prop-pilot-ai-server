import uuid
from typing import Any

import pytest
from httpx import AsyncClient

from app.core.exceptions.errors import LLMUnavailableError
from app.integrations.embeddings.dependencies import get_embedding_client
from app.integrations.llm.base import ChatMessage, LLMReply, ToolRunner, ToolSpec
from app.integrations.llm.dependencies import get_llm_provider
from app.main import app
from tests.conftest import bearer
from tests.test_followups import FOLLOWUPS
from tests.test_knowledge import KNOWLEDGE, FakeEmbeddingClient
from tests.test_leads import LEADS
from tests.test_properties import PROPERTIES, sample_property

CHAT = "/api/v1/chat"


class ScriptedLLMProvider:
    """Test LLM that runs scripted tool calls against the real database."""

    def __init__(
        self,
        tool_plan: list[tuple[str, dict[str, Any]]] | None = None,
        reply_text: str = "Here are your results.",
        fail: bool = False,
    ) -> None:
        self.tool_plan = tool_plan or []
        self.reply_text = reply_text
        self.fail = fail
        self.seen_messages: list[list[ChatMessage]] = []
        self.tool_results: list[dict[str, Any]] = []

    async def chat(self, system: str, messages: list[ChatMessage]) -> str:
        if self.fail:
            raise LLMUnavailableError("down")
        return self.reply_text

    async def chat_with_tools(
        self,
        system: str,
        messages: list[ChatMessage],
        tools: list[ToolSpec],
        run_tool: ToolRunner,
    ) -> LLMReply:
        if self.fail:
            raise LLMUnavailableError("down")
        self.seen_messages.append(list(messages))
        called: list[str] = []
        for name, args in self.tool_plan:
            result = await run_tool(name, args)
            self.tool_results.append(result)
            called.append(f"{name}({args})")
        return LLMReply(text=self.reply_text, tool_calls=called)


@pytest.fixture
def use_llm():
    def _install(provider: ScriptedLLMProvider) -> ScriptedLLMProvider:
        app.dependency_overrides[get_llm_provider] = lambda: provider
        return provider

    yield _install
    app.dependency_overrides.pop(get_llm_provider, None)


@pytest.fixture
def fake_embedder():
    embedder = FakeEmbeddingClient()
    app.dependency_overrides[get_embedding_client] = lambda: embedder
    try:
        yield embedder
    finally:
        app.dependency_overrides.pop(get_embedding_client, None)


# ---------- persisted multi-turn sessions & isolation ----------


async def test_persisted_multi_turn_chat_and_session_lifecycle(
    client: AsyncClient, user_token: str, register, login, use_llm
) -> None:
    llm = use_llm(ScriptedLLMProvider(reply_text="I can help you find flats in Dhaka."))
    headers = bearer(user_token)

    # Turn 1 creates a new persisted session
    t1 = await client.post(
        CHAT,
        headers=headers,
        json={"content": "Looking for a 3-bed flat in Dhanmondi"},
    )
    assert t1.status_code == 200
    session_id = t1.json()["session_id"]
    uuid.UUID(session_id)

    # Turn 2 with session_id automatically includes Turn 1 history
    t2 = await client.post(
        CHAT,
        headers=headers,
        json={"session_id": session_id, "content": "My budget is 2 crore BDT"},
    )
    assert t2.status_code == 200
    assert t2.json()["session_id"] == session_id
    assert len(llm.seen_messages[1]) == 3  # turn1 user, turn1 assistant, turn2 user
    assert llm.seen_messages[1][0].content == "Looking for a 3-bed flat in Dhanmondi"

    # Sessions list & detail
    sessions = (await client.get(f"{CHAT}/sessions", headers=headers)).json()
    assert len(sessions) == 1
    assert sessions[0]["id"] == session_id

    detail = (await client.get(f"{CHAT}/sessions/{session_id}", headers=headers)).json()
    assert len(detail["messages"]) == 4

    # Another user cannot read, post to, or delete this session -> 403
    await register(email="other@example.com", full_name="Other User")
    other_headers = bearer(await login(email="other@example.com"))
    assert (
        await client.get(f"{CHAT}/sessions/{session_id}", headers=other_headers)
    ).status_code == 403
    assert (
        await client.post(
            CHAT,
            headers=other_headers,
            json={"session_id": session_id, "content": "Hijack"},
        )
    ).status_code == 403
    assert (
        await client.delete(f"{CHAT}/sessions/{session_id}", headers=other_headers)
    ).status_code == 403

    # Owner deletes session -> 204, then 404
    assert (
        await client.delete(f"{CHAT}/sessions/{session_id}", headers=headers)
    ).status_code == 204
    assert (
        await client.get(f"{CHAT}/sessions/{session_id}", headers=headers)
    ).status_code == 404


async def test_guest_chat_accepts_stateless_history(
    client: AsyncClient, use_llm
) -> None:
    llm = use_llm(ScriptedLLMProvider(reply_text="Sure!"))
    res = await client.post(
        CHAT,
        json={
            "content": "And what about Uttara?",
            "history": [
                {"role": "user", "content": "Show flats in Mirpur"},
                {"role": "assistant", "content": "Found 2 flats in Mirpur."},
            ],
        },
    )
    assert res.status_code == 200
    assert len(llm.seen_messages[0]) == 3


# ---------- DB-backed tool calling & RAG ----------


async def test_chat_property_and_rag_tools_hit_real_database(
    client: AsyncClient, admin_token: str, use_llm, fake_embedder
) -> None:
    admin_headers = bearer(admin_token)
    for slug, area, price in [
        ("dhanmondi-flat-a", "Dhanmondi", "21000000.00"),
        ("uttara-flat-b", "Uttara", "13500000.00"),
    ]:
        res = await client.post(
            PROPERTIES,
            headers=admin_headers,
            json=sample_property(slug=slug, title=f"{area} Flat", area=area, price_bdt=price),
        )
        assert res.status_code == 201

    assert (await client.post(f"{KNOWLEDGE}/ingest", headers=admin_headers)).status_code == 200

    llm = use_llm(
        ScriptedLLMProvider(
            tool_plan=[
                ("search_properties", {"city": "Dhaka", "max_price": 25000000}),
                ("get_property_details", {"slug": "dhanmondi-flat-a"}),
                ("compare_properties", {"slugs": ["dhanmondi-flat-a", "uttara-flat-b"]}),
                (
                    "match_properties",
                    {
                        "listing_type": "sale",
                        "preferred_city": "Dhaka",
                        "preferred_area": "Dhanmondi",
                        "budget_max_bdt": 23000000,
                    },
                ),
                ("search_knowledge_base", {"query": "home loans EMI DBH", "source": "policy"}),
                ("search_knowledge_base", {"query": "quantum astrophysics nebula"}),
            ],
            reply_text="Found matching properties and home loan info.",
        )
    )

    res = await client.post(CHAT, json={"content": "Find Dhaka flats and home loan info"})
    assert res.status_code == 200
    assert len(res.json()["tool_calls"]) == 6

    search_out, detail_out, compare_out, match_out, rag_hit, rag_miss = llm.tool_results
    assert search_out["total"] == 2
    assert detail_out["slug"] == "dhanmondi-flat-a"
    assert len(compare_out["properties"]) == 2
    assert match_out["matches"][0]["slug"] == "dhanmondi-flat-a"
    assert rag_hit["found"] is True
    assert "Home Loans" in rag_hit["sections"][0]["title"]
    assert rag_miss["found"] is False
    assert rag_miss["sections"] == []


async def test_chat_capture_lead_and_schedule_followup_tools(
    client: AsyncClient, admin_token: str, user_token: str, use_llm
) -> None:
    admin_headers = bearer(admin_token)
    await client.post(
        PROPERTIES,
        headers=admin_headers,
        json=sample_property(slug="gulshan-visit-flat", area="Gulshan"),
    )

    # First turn captures a hot lead via tool calling
    llm1 = use_llm(
        ScriptedLLMProvider(
            tool_plan=[
                (
                    "capture_lead",
                    {
                        "full_name": "Nadia Karim",
                        "email": "nadia@dhaka.bd",
                        "phone": "+8801711555666",
                        "listing_type": "sale",
                        "preferred_type": "apartment",
                        "preferred_city": "Dhaka",
                        "preferred_area": "Gulshan",
                        "budget_max_bdt": 30000000,
                        "min_bedrooms": 3,
                        "timeline": "immediate",
                    },
                )
            ],
            reply_text="Saved your profile!",
        )
    )
    r1 = await client.post(
        CHAT, headers=bearer(user_token), json={"content": "I am Nadia, ready to buy now"}
    )
    assert r1.status_code == 200
    lead_id = llm1.tool_results[0]["lead_id"]
    assert llm1.tool_results[0]["tier"] == "hot"

    # Verify lead persisted in DB
    lead_res = await client.get(f"{LEADS}/{lead_id}", headers=admin_headers)
    assert lead_res.status_code == 200
    assert lead_res.json()["source"] == "ai_chat"

    # Second turn schedules a site visit follow-up via tool calling
    llm2 = use_llm(
        ScriptedLLMProvider(
            tool_plan=[
                (
                    "schedule_followup",
                    {
                        "lead_id": lead_id,
                        "property_slug": "gulshan-visit-flat",
                        "channel": "site_visit",
                    },
                )
            ],
            reply_text="Site visit scheduled!",
        )
    )
    r2 = await client.post(
        CHAT,
        headers=bearer(user_token),
        json={"session_id": r1.json()["session_id"], "content": "Book a visit"},
    )
    assert r2.status_code == 200
    fup_id = llm2.tool_results[0]["followup_id"]
    fup_res = await client.get(f"{FOLLOWUPS}/{fup_id}", headers=admin_headers)
    assert fup_res.status_code == 200
    assert fup_res.json()["channel"] == "site_visit"
    assert fup_res.json()["trigger"] == "ai_assistant"


async def test_llm_unavailable_returns_503(client: AsyncClient, use_llm) -> None:
    use_llm(ScriptedLLMProvider(fail=True))
    res = await client.post(CHAT, json={"content": "Hello"})
    assert res.status_code == 503
