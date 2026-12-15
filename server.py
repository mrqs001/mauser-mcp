"""Local read-only MCP. Advertise only tools and arguments backed by verified readers."""
import asyncio
import json
from pathlib import Path

from mcp import types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server

from live import search_products
from shopping import SiteUnavailable

server = Server("mauser-search")
lock = asyncio.Lock()


def search_spec():
    tools = json.loads(Path(__file__).with_name("tools.json").read_text())["tools"]
    spec = next(t for t in tools if t["name"] == "search_products")
    schema = spec["inputSchema"]
    # These filter submissions need their own verified exchanges.
    for name in ("filters", "sort"):
        del schema["properties"][name]
    del schema["$defs"]
    spec["description"] = (
        "Search Mauser.pt live. Use preview for quick product, term, brand and category hints. "
        "For full results omit preview and use next_offset. Stock hints never confirm quantity."
    )
    return types.Tool(**spec)


@server.list_tools()
async def list_tools():
    return [search_spec()]


@server.call_tool()
async def call_tool(name: str, arguments: dict) -> dict:
    if name != "search_products":
        raise ValueError("unknown_tool")
    # Keep network settings private even if a client skips schema validation.
    if set(arguments) - {"query", "limit", "offset", "preview"}:
        raise ValueError("unsupported_parameters")
    async with lock:
        try:
            return await asyncio.to_thread(search_products, **arguments)
        except SiteUnavailable as exc:
            raise ValueError(str(exc)) from None
        except ValueError:
            raise ValueError("unverified_search_response") from None


async def main():
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
