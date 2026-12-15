"""Opt-in MCP smoke test. Contacts the public catalogue and saves no responses."""
import asyncio
from datetime import timedelta
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = Path(__file__).resolve().parents[1] / "server.py"
EXPECTED = {"mauser_status", "list_categories", "browse_category",
            "search_products", "get_product", "check_bom"}


async def check(client):
    await client.initialize()
    tools = (await client.list_tools()).tools
    assert {t.name for t in tools} == EXPECTED
    assert all(t.annotations.readOnlyHint for t in tools)

    async def call(name, **args):
        reply = await client.call_tool(name, args, read_timeout_seconds=timedelta(seconds=75))
        if reply.isError:
            raise RuntimeError(f"{name} failed with {reply.content[0].text[:100]}")
        data = reply.structuredContent
        assert data and data["source"] and data["observed_at"]
        print(name, "OK", flush=True)
        await asyncio.sleep(1)
        return data

    status = await call("mauser_status")
    assert status["ok"]
    roots = await call("list_categories")
    maker = next(c["path"] for c in roots["categories"] if c["path"] == "/desenvolvimento-e-maker")
    page = await call("browse_category", path=maker, page=2)
    assert page["page"] == 2 and page["products"]
    hints = await call("search_products", query="oled", preview=True)
    assert hints["source"] == "autocomplete" and "suggested_total" in hints
    results = await call("search_products", query="oled", filters={"in_stock": True},
                         sort="price_asc", offset=24, limit=4)
    assert results["applied_filters"]["in_stock"] and results["products"]
    dial = await call("get_product", sku_or_url="095-5996")
    assert dial["sku"] == "095-5996" and dial["specs"] and dial["stores"]
    basket = await call("check_bom", lines=[
        {"sku": dial["sku"], "url": dial["url"], "quantity": 1, "unit": "und"},
        {"sku": "047-6021", "quantity": 1, "unit": "und"},
    ])
    assert basket["pricing_complete"] and "online" in basket["coverage"]
    assert len(basket["lines"]) == 2 and not basket["unresolved"]
    print("Basket EUR", basket["estimate_eur"], "before delivery")
    print("Complete channels", basket["complete_channels"], "at", basket["observed_at"])


async def main():
    params = StdioServerParameters(command=sys.executable, args=[str(SERVER)])
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await check(client)


if __name__ == "__main__":
    asyncio.run(main())
