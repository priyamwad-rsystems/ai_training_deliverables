"""Tool registry. access is read or write. Nothing registered here writes inventory.db."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from src.tools.general_tools import calculator, weather, web_search
from src.tools.inventory_tools import get_stock_level, list_low_stock
from src.tools.order_tools import get_order_status

Access = Literal["read", "write"]


@dataclass(frozen=True)
class ToolSpec:
    name: str
    access: Access
    description: str
    fn: Callable


REGISTRY: dict[str, ToolSpec] = {
    spec.name: spec
    for spec in (
        ToolSpec(
            "calculator",
            "read",
            "Evaluate an arithmetic expression. args: {expression: str}",
            calculator,
        ),
        ToolSpec(
            "weather",
            "read",
            "Current temperature for a city via Open-Meteo. args: {city: str}",
            weather,
        ),
        ToolSpec(
            "web_search",
            "read",
            "Search a fixed three-page set. args: {query: str}",
            web_search,
        ),
        ToolSpec(
            "get_stock_level",
            "read",
            "On-hand, allocated, and available for one SKU. args: {sku: str}",
            get_stock_level,
        ),
        ToolSpec(
            "list_low_stock",
            "read",
            "SKUs below the stored reorder point. args: {}",
            list_low_stock,
        ),
        ToolSpec(
            "get_order_status",
            "read",
            "Status, dates, and lines for one sales order. args: {order_id: str}",
            get_order_status,
        ),
    )
}


def require(name: str) -> ToolSpec:
    try:
        return REGISTRY[name]
    except KeyError as error:
        known = ", ".join(sorted(REGISTRY))
        raise KeyError(f"Unknown tool {name!r}. Known tools: {known}") from error
