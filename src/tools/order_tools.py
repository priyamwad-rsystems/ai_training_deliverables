"""Sales-order lookups. Read-only. Customer contact fields are not returned."""

from __future__ import annotations

from pydantic import BaseModel

from src.tools.db import connect


class OrderLine(BaseModel):
    line_no: int
    sku: str
    qty_ordered: int
    qty_shipped: int


class OrderStatus(BaseModel):
    order_id: str
    status: str | None
    order_date: str | None
    promised_date: str | None
    delivered_date: str | None
    warehouse: str | None
    lines: list[OrderLine]


def get_order_status(order_id: str) -> OrderStatus | None:
    """Header and lines for one sales order, or None when the id is unknown."""
    with connect() as connection:
        header = connection.execute(
            """
            SELECT order_id, status, order_date, promised_date, delivered_date, warehouse
            FROM sales_orders
            WHERE order_id = ?
            """,
            (order_id,),
        ).fetchone()
        if header is None:
            return None
        lines = connection.execute(
            """
            SELECT line_no, sku, qty_ordered, qty_shipped
            FROM order_lines
            WHERE order_id = ?
            ORDER BY line_no
            """,
            (order_id,),
        ).fetchall()
    return OrderStatus(
        order_id=header["order_id"],
        status=header["status"],
        order_date=header["order_date"],
        promised_date=header["promised_date"],
        delivered_date=header["delivered_date"],
        warehouse=header["warehouse"],
        lines=[OrderLine.model_validate(dict(line)) for line in lines],
    )
