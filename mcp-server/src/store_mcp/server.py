"""MCP server exposing the demo store to AI assistants (Claude Desktop, Claude Code, any MCP client)."""

from __future__ import annotations

import argparse
from typing import Literal, Optional

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import store
from .db import connect, db_path

mcp = MCPServer(
    "store",
    version="0.1.0",
    instructions=(
        "Tools for a demo online shop in India (prices in INR). "
        "Before showing any order details, ask the customer for the order number AND the last 4 digits "
        "of the phone number on the order. Never guess or invent order data: only report what the tools return. "
        "Returns are allowed within 7 days of delivery; grocery and beauty items are non-returnable."
    ),
)

_conn = None


def conn():
    global _conn
    if _conn is None:
        _conn = connect()
    return _conn


def _run(fn, *args):
    """Call store logic; turn policy/validation errors into ToolError so the model sees the reason.
    (MCP 2.x hides the text of any other exception from the model.)"""
    try:
        return fn(conn(), *args)
    except store.StoreError as exc:
        raise ToolError(str(exc)) from exc


Category = Literal["footwear", "clothing", "electronics", "home_kitchen", "grocery", "beauty"]
Reason = Literal["damaged", "wrong_item", "size_fit", "quality", "not_as_described", "changed_mind"]


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def search_products(
    query: str = "",
    category: Optional[Category] = None,
    max_price_inr: Optional[int] = None,
    returnable_only: bool = False,
    in_stock_only: bool = False,
    limit: int = 10,
) -> list[dict]:
    """Search the shop's products by keywords (e.g. "running shoes") with optional filters
    for category, maximum price in INR, returnable items only and in-stock items only."""
    return _run(store.search_products, query, category, max_price_inr, returnable_only, in_stock_only, limit)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def check_stock(product_id: str) -> dict:
    """Check whether a product is available. Use the product_id from search_products, e.g. "P001"."""
    return _run(store.check_stock, product_id)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))
def get_order_status(order_id: int, phone_last4: str) -> dict:
    """Get the status, items, courier, tracking number and delivery date of an order.
    Requires the order number and the last 4 digits of the customer's phone number."""
    return _run(store.get_order_status, order_id, phone_last4)


@mcp.tool(annotations=ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False))
def create_return(order_id: int, phone_last4: str, product_id: str, reason: Reason, qty: int = 1) -> dict:
    """Create a return request for one product in a delivered order, if the return policy allows it.
    Only call this after the customer has confirmed they want to return the item."""
    return _run(store.create_return, order_id, phone_last4, product_id, reason, qty)


def main() -> None:
    parser = argparse.ArgumentParser(description="Demo store MCP server")
    parser.add_argument("--reset-db", action="store_true", help="delete and re-create the demo database, then exit")
    args = parser.parse_args()
    if args.reset_db:
        connect(reset=True).close()
        print(f"Demo database re-created at {db_path()}")
        return
    mcp.run()  # stdio transport


if __name__ == "__main__":
    main()
