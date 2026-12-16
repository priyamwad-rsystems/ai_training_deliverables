"""Stock lookups. Every function uses a read-only connection and bound parameters."""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.tools.db import connect


class StockPosition(BaseModel):
    sku: str
    name: str
    warehouse: str
    on_hand: int
    allocated: int
    available: int
    reorder_point: int = Field(description="Stored policy reorder point")


class LowStockRow(BaseModel):
    sku: str
    name: str
    warehouse: str
    on_hand: int
    reorder_point: int
    shortfall: int


def get_stock_level(sku: str) -> list[StockPosition]:
    """On-hand, allocated, and available for one SKU. Empty when the SKU is unknown."""
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand, s.allocated, p.reorder_point
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE p.sku = ?
            ORDER BY s.warehouse
            """,
            (sku,),
        ).fetchall()
    return [
        StockPosition(
            sku=row["sku"],
            name=row["name"],
            warehouse=row["warehouse"],
            on_hand=row["on_hand"],
            allocated=row["allocated"],
            available=row["on_hand"] - row["allocated"],
            reorder_point=row["reorder_point"],
        )
        for row in rows
    ]


def list_low_stock() -> list[LowStockRow]:
    """SKUs whose on-hand quantity is below the stored reorder point."""
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand, p.reorder_point,
                   p.reorder_point - s.on_hand AS shortfall
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE s.on_hand < p.reorder_point
            ORDER BY shortfall DESC, p.sku
            """
        ).fetchall()
    return [LowStockRow.model_validate(dict(row)) for row in rows]
