"""MCP server for the read-only inventory and order tools.

Run from the repo root:

    PYTHONPATH=. uv run --project supply-chain-agent python -m src.tools.mcp_server
"""

from __future__ import annotations

import json

from mcp.server.mcpserver import MCPServer

from src.tools.inventory_tools import get_stock_level, list_low_stock
from src.tools.order_tools import get_order_status

server = MCPServer(
    "inventory",
    instructions="Read-only tools against inventory.db. They cannot update or drop tables.",
)


@server.tool()
def stock_level(sku: str) -> str:
    """On-hand, allocated, and available for one SKU."""
    rows = get_stock_level(sku)
    return json.dumps([row.model_dump() for row in rows])


@server.tool()
def low_stock() -> str:
    """SKUs below their stored reorder point, largest shortfall first."""
    rows = list_low_stock()
    return json.dumps([row.model_dump() for row in rows])


@server.tool()
def order_status(order_id: str) -> str:
    """Status, dates, and lines for one sales order. Contact fields are omitted."""
    order = get_order_status(order_id)
    if order is None:
        return json.dumps({"found": False, "order_id": order_id})
    return json.dumps({"found": True, **order.model_dump()})


if __name__ == "__main__":
    server.run("stdio")
