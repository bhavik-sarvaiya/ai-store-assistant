"""Start the server over stdio (like Claude Desktop does) and call each tool once.
Run: uv run python tests/smoke_stdio.py"""
import asyncio
import os
import sys
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    env = dict(os.environ, STORE_DB_PATH=os.path.join(tempfile.mkdtemp(), "store.db"))
    params = StdioServerParameters(command=sys.executable, args=["-m", "store_mcp.server"], env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            print("tools:", [t.name for t in tools.tools])
            calls = [
                ("search_products", {"query": "running shoes", "max_price_inr": 3000, "limit": 2}),
                ("check_stock", {"product_id": "P001"}),
                ("get_order_status", {"order_id": 1042, "phone_last4": "1042"}),
                ("get_order_status", {"order_id": 1042, "phone_last4": "0000"}),
                ("create_return", {"order_id": 1044, "phone_last4": "1042", "product_id": "P004", "reason": "quality"}),
            ]
            for name, args in calls:
                result = await session.call_tool(name, args)
                text = result.content[0].text if result.content else ""
                print(f"\n{name} {args}\n  error={result.is_error}  {text[:220]}")


asyncio.run(main())
