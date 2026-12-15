"""Read stock positions and sales orders from inventory.db."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB_PATH = Path(__file__).with_name("inventory.db")

app = FastAPI(title="Supply chain inventory")


class StockLocation(BaseModel):
    warehouse: str
    on_hand: int
    allocated: int
    available: int
    reorder_point: int


class StockResponse(BaseModel):
    sku: str
    name: str
    locations: list[StockLocation]


class OrderLine(BaseModel):
    line_no: int
    sku: str
    qty_ordered: int
    qty_shipped: int


class OrderResponse(BaseModel):
    order_id: str
    customer_id: str | None
    order_date: str | None
    promised_date: str | None
    delivered_date: str | None
    status: str | None
    warehouse: str | None
    lines: list[OrderLine]


class ErrorDetail(BaseModel):
    detail: str


@contextmanager
def connect():
    """Open inventory.db with a read-only URI: file:<path>?mode=ro."""
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()


@app.get(
    "/stock/{sku}",
    response_model=StockResponse,
    responses={404: {"model": ErrorDetail, "description": "SKU not found"}},
)
def get_stock(sku: str) -> StockResponse:
    """Return on-hand, allocated, and available quantity for a SKU."""
    with connect() as connection:
        rows = connection.execute(
            """
            SELECT sku, name, warehouse, on_hand, allocated, available, reorder_point
            FROM v_stock
            WHERE sku = ?
            ORDER BY warehouse
            """,
            (sku,),
        ).fetchall()
    if not rows:
        raise HTTPException(status_code=404, detail="SKU not found")
    return StockResponse(
        sku=rows[0]["sku"],
        name=rows[0]["name"],
        locations=[
            StockLocation(
                warehouse=row["warehouse"],
                on_hand=row["on_hand"],
                allocated=row["allocated"],
                available=row["available"],
                reorder_point=row["reorder_point"],
            )
            for row in rows
        ],
    )


@app.get(
    "/orders/{order_id}",
    response_model=OrderResponse,
    responses={404: {"model": ErrorDetail, "description": "Order not found"}},
)
def get_order(order_id: str) -> OrderResponse:
    """Return a sales order and its lines. Customer contact details are omitted."""
    with connect() as connection:
        order = connection.execute(
            """
            SELECT order_id, customer_id, order_date, promised_date,
                   delivered_date, status, warehouse
            FROM v_orders
            WHERE order_id = ?
            """,
            (order_id,),
        ).fetchone()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        lines = connection.execute(
            """
            SELECT line_no, sku, qty_ordered, qty_shipped
            FROM v_order_lines
            WHERE order_id = ?
            ORDER BY line_no
            """,
            (order_id,),
        ).fetchall()
    return OrderResponse(
        order_id=order["order_id"],
        customer_id=order["customer_id"],
        order_date=order["order_date"],
        promised_date=order["promised_date"],
        delivered_date=order["delivered_date"],
        status=order["status"],
        warehouse=order["warehouse"],
        lines=[
            OrderLine(
                line_no=line["line_no"],
                sku=line["sku"],
                qty_ordered=line["qty_ordered"],
                qty_shipped=line["qty_shipped"],
            )
            for line in lines
        ],
    )
