import json
from typing import Any

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import (
    StreamableHTTPASGIApp,
    StreamableHTTPSessionManager,
)
from mcp.shared.exceptions import MCPError

from app.core.exceptions.errors import NotFoundError
from app.db.session import SessionLocal
from app.integrations.email.dependencies import get_email_sender
from app.integrations.embeddings.dependencies import get_embedding_client
from app.modules.chat.tools import TOOLS, ToolServices, execute_tool
from app.modules.followups.repositories import FollowUpRepository
from app.modules.followups.services import FollowUpService
from app.modules.knowledge.repositories import KnowledgeRepository
from app.modules.knowledge.services import KnowledgeService
from app.modules.leads.repositories import LeadRepository
from app.modules.leads.services import LeadService
from app.modules.properties.repositories import PropertyRepository
from app.modules.properties.schemas import PropertyFilters
from app.modules.properties.services import PropertyService

PROPERTY_URI = "proppilot://properties/"


def _build_tool_services(session) -> ToolServices:
    prop_repo = PropertyRepository(session)
    lead_repo = LeadRepository(session)
    followup_repo = FollowUpRepository(session)
    return ToolServices(
        properties=PropertyService(prop_repo),
        leads=LeadService(lead_repo, prop_repo, followup_repo),
        followups=FollowUpService(
            followup_repo, lead_repo, prop_repo, get_email_sender()
        ),
        knowledge=KnowledgeService(
            KnowledgeRepository(session), get_embedding_client()
        ),
    )


async def list_tools(ctx, params) -> types.ListToolsResult:
    tools = [
        types.Tool(
            name=spec.name,
            description=spec.description,
            input_schema=spec.parameters,
        )
        for spec in TOOLS
    ]
    return types.ListToolsResult(tools=tools)


async def call_tool(ctx, params: types.CallToolRequestParams) -> types.CallToolResult:
    async with SessionLocal() as session:
        services = _build_tool_services(session)
        result: dict[str, Any] = await execute_tool(
            services, params.name, params.arguments or {}
        )
        await session.commit()
    return types.CallToolResult(
        content=[types.TextContent(text=json.dumps(result, ensure_ascii=False))],
        is_error="error" in result,
    )


async def list_resources(ctx, params) -> types.ListResourcesResult:
    async with SessionLocal() as session:
        properties = PropertyService(PropertyRepository(session))
        page = await properties.list_properties(PropertyFilters(page_size=50))
    return types.ListResourcesResult(
        resources=[
            types.Resource(
                uri=f"{PROPERTY_URI}{p.slug}",
                name=p.title,
                mime_type="application/json",
            )
            for p in page.items
        ]
    )


async def list_resource_templates(
    ctx, params
) -> types.ListResourceTemplatesResult:
    template = types.ResourceTemplate(
        uri_template=f"{PROPERTY_URI}{{slug}}",
        name="property",
        description="One PropPilot AI property listing (BDT price, location, specs, amenities) as JSON.",
        mime_type="application/json",
    )
    return types.ListResourceTemplatesResult(resource_templates=[template])


async def read_resource(
    ctx, params: types.ReadResourceRequestParams
) -> types.ReadResourceResult:
    uri_str = str(params.uri)
    if not uri_str.startswith(PROPERTY_URI):
        raise MCPError(-32002, f"Unknown resource: {uri_str}")
    slug = uri_str.removeprefix(PROPERTY_URI)
    async with SessionLocal() as session:
        properties = PropertyService(PropertyRepository(session))
        try:
            prop = await properties.get_property(slug)
        except NotFoundError as exc:
            raise MCPError(-32002, str(exc)) from exc
    text = json.dumps(
        prop.model_dump(mode="json", exclude={"id", "is_active"}), ensure_ascii=False
    )
    return types.ReadResourceResult(
        contents=[
            types.TextResourceContents(
                uri=params.uri, mime_type="application/json", text=text
            )
        ]
    )


COMPARE_PROMPT = types.Prompt(
    name="compare_properties",
    description="Compare two PropPilot AI property listings side by side in BDT.",
    arguments=[
        types.PromptArgument(name="slug_a", required=True),
        types.PromptArgument(name="slug_b", required=True),
    ],
)

QUALIFY_LEAD_PROMPT = types.Prompt(
    name="qualify_lead",
    description="Match available Bangladesh properties for a buyer budget and capture a scored lead.",
    arguments=[
        types.PromptArgument(name="city", required=True),
        types.PromptArgument(name="budget_bdt", required=True),
    ],
)


async def list_prompts(ctx, params) -> types.ListPromptsResult:
    return types.ListPromptsResult(prompts=[COMPARE_PROMPT, QUALIFY_LEAD_PROMPT])


async def get_prompt(
    ctx, params: types.GetPromptRequestParams
) -> types.GetPromptResult:
    args = params.arguments or {}
    if params.name == COMPARE_PROMPT.name:
        if "slug_a" not in args or "slug_b" not in args:
            raise MCPError(-32602, "Both slug_a and slug_b are required")
        text = (
            f"Compare the properties '{args['slug_a']}' and '{args['slug_b']}' for a buyer. "
            "Call compare_properties with both slugs, then summarize the key differences "
            "(price in BDT, location, sq ft, bedrooms, amenities) and recommend the better fit."
        )
    elif params.name == QUALIFY_LEAD_PROMPT.name:
        if "city" not in args or "budget_bdt" not in args:
            raise MCPError(-32602, "Both city and budget_bdt are required")
        text = (
            f"A buyer is looking for a property in {args['city']} with a maximum budget of "
            f"BDT {args['budget_bdt']}. Call match_properties to find the top 3 options, "
            "present them clearly, and ask for their name and email to save them via capture_lead."
        )
    else:
        raise MCPError(-32602, f"Unknown prompt: {params.name}")

    return types.GetPromptResult(
        messages=[
            types.PromptMessage(role="user", content=types.TextContent(text=text))
        ]
    )


server = Server(
    "proppilot-ai",
    on_list_tools=list_tools,
    on_call_tool=call_tool,
    on_list_resources=list_resources,
    on_list_resource_templates=list_resource_templates,
    on_read_resource=read_resource,
    on_list_prompts=list_prompts,
    on_get_prompt=get_prompt,
)

session_manager = StreamableHTTPSessionManager(app=server)
mcp_asgi_app = StreamableHTTPASGIApp(session_manager)
