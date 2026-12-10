"""Verify the PropPilot AI MCP server over Streamable HTTP or stdio.

Usage:
    uv run python -m scripts.mcp_check                      # HTTP http://127.0.0.1:8002/mcp
    uv run python -m scripts.mcp_check http://localhost:8000/mcp
    uv run python -m scripts.mcp_check stdio                # stdio transport
"""

import asyncio
import os
import sys
from pathlib import Path

from mcp import Client
from mcp.client.stdio import StdioServerParameters
from mcp.client.streamable_http import streamable_http_client

ARG = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8002/mcp"


def connect() -> Client:
    if ARG == "stdio":
        root = Path(__file__).resolve().parent.parent
        params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "app.mcp.stdio"],
            cwd=root,
            env=dict(os.environ),
        )
        return Client(params)
    return Client(streamable_http_client(ARG))


async def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    async with connect() as client:
        print(f"Connected to {ARG}\n")

        print("TOOLS")
        for tool in (await client.list_tools()).tools:
            print(f"  - {tool.name}: {(tool.description or '').split('.')[0]}")

        print("\nCALL search_properties (Dhaka)")
        result = await client.call_tool("search_properties", {"city": "Dhaka"})
        print(result.content[0].text[:400])

        caps = client.server_capabilities
        if caps.resources:
            print("\nRESOURCE TEMPLATES")
            for tmpl in (await client.list_resource_templates()).resource_templates:
                print(f"  - {tmpl.uri_template}")
            resources = (await client.list_resources()).resources
            print(f"RESOURCES ({len(resources)} active properties)")
            for res in resources[:3]:
                print(f"  - {res.uri} ({res.name})")

        if caps.prompts:
            print("\nPROMPTS")
            for prompt in (await client.list_prompts()).prompts:
                print(f"  - {prompt.name}: {prompt.description}")


if __name__ == "__main__":
    asyncio.run(main())
