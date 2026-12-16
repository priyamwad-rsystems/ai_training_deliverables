#!/usr/bin/env python3
"""Call the inventory MCP server from the official Python client."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

from llm_foundations import ROOT, Tee

RESULTS = ROOT / "mcp_lab_results.txt"


def _text(result) -> str:
    parts = []
    for block in result.content:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return "\n".join(parts)


async def main() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ROOT)
    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "src.tools.mcp_server"],
        cwd=ROOT,
        env=env,
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = [tool.name for tool in listed.tools]
            print("Tools advertised by the server:", ", ".join(names))
            stock = await session.call_tool("stock_level", {"sku": "SKU-008"})
            print("stock_level SKU-008:")
            print(_text(stock))
            low = await session.call_tool("low_stock", {})
            print("low_stock count check: response starts", _text(low)[:80])
            order = await session.call_tool("order_status", {"order_id": "SO-2404"})
            print("order_status SO-2404:")
            print(_text(order))


if __name__ == "__main__":
    tee = Tee(RESULTS)
    sys.stdout = tee
    try:
        asyncio.run(main())
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS}", file=sys.stderr)
