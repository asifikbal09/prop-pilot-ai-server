import json

import pytest
from httpx import AsyncClient
from mcp import types
from mcp.shared.exceptions import MCPError

from app.mcp.server import (
    PROPERTY_URI,
    call_tool,
    get_prompt,
    list_prompts,
    list_resource_templates,
    list_resources,
    list_tools,
    read_resource,
)
from tests.conftest import bearer
from tests.test_properties import PROPERTIES, sample_property


async def test_mcp_lists_tools_templates_and_prompts() -> None:
    tools_res = await list_tools(None, None)
    names = {t.name for t in tools_res.tools}
    assert {
        "search_properties",
        "get_property_details",
        "compare_properties",
        "match_properties",
        "capture_lead",
        "schedule_followup",
        "search_knowledge_base",
    }.issubset(names)

    templates = (await list_resource_templates(None, None)).resource_templates
    assert any(t.uri_template == f"{PROPERTY_URI}{{slug}}" for t in templates)

    prompts = (await list_prompts(None, None)).prompts
    assert {p.name for p in prompts} == {"compare_properties", "qualify_lead"}


async def test_mcp_call_tool_and_read_resource_use_real_db(
    client: AsyncClient, admin_token: str
) -> None:
    res = await client.post(
        PROPERTIES,
        headers=bearer(admin_token),
        json=sample_property(
            slug="mcp-gulshan-flat",
            title="MCP Gulshan 3-Bed Flat",
            area="Gulshan",
            price_bdt="35000000.00",
        ),
    )
    assert res.status_code == 201

    # Call search_properties via MCP
    tool_result = await call_tool(
        None,
        types.CallToolRequestParams(
            name="search_properties", arguments={"city": "Dhaka"}
        ),
    )
    assert tool_result.is_error is False
    payload = json.loads(tool_result.content[0].text)
    assert payload["total"] == 1
    assert payload["properties"][0]["slug"] == "mcp-gulshan-flat"

    # List and read property resource via MCP
    resources = (await list_resources(None, None)).resources
    assert any(str(r.uri) == f"{PROPERTY_URI}mcp-gulshan-flat" for r in resources)

    read_res = await read_resource(
        None,
        types.ReadResourceRequestParams(uri=f"{PROPERTY_URI}mcp-gulshan-flat"),
    )
    prop_json = json.loads(read_res.contents[0].text)
    assert prop_json["title"] == "MCP Gulshan 3-Bed Flat"
    assert prop_json["price_bdt"] == "35000000.00"

    # Unknown resource raises MCPError
    with pytest.raises(MCPError):
        await read_resource(
            None,
            types.ReadResourceRequestParams(uri=f"{PROPERTY_URI}does-not-exist"),
        )


async def test_mcp_prompts_render_and_validate_arguments() -> None:
    compare = await get_prompt(
        None,
        types.GetPromptRequestParams(
            name="compare_properties",
            arguments={"slug_a": "flat-a", "slug_b": "flat-b"},
        ),
    )
    assert "flat-a" in compare.messages[0].content.text
    assert "BDT" in compare.messages[0].content.text

    qualify = await get_prompt(
        None,
        types.GetPromptRequestParams(
            name="qualify_lead",
            arguments={"city": "Dhaka", "budget_bdt": "20000000"},
        ),
    )
    assert "Dhaka" in qualify.messages[0].content.text

    with pytest.raises(MCPError):
        await get_prompt(
            None,
            types.GetPromptRequestParams(name="compare_properties", arguments={}),
        )

    with pytest.raises(MCPError):
        await get_prompt(
            None,
            types.GetPromptRequestParams(name="unknown_prompt", arguments={}),
        )
