#!/usr/bin/env python3
"""Reorder point, safety stock, and days of supply for five SKUs.

The five SKUs are ones a planner would actually open this week. Each has
demand in the order history and at least one approved supplier:

  SKU-008 Gasket      on hand is 0 and SO-2404 is backordered
  SKU-001 Hex Bolt    25 of 40 on hand are already allocated to SO-2401
  SKU-012 O-Ring      stored reorder point is 150 and on hand is 149
  SKU-006 Copper Wire short, with a 12-day approved lead time
  SKU-004 Cotter Pin  short, and already on open PO-5001

Formulas, for a demand window from the first order date through date('now'):

  average daily demand = units ordered in the window / days in the window
  safety stock         = 1.65 * stdev(daily demand) * sqrt(lead time in days)
  reorder point        = average daily demand * lead time + safety stock
  days of supply       = on hand / average daily demand

1.65 is the normal factor for about a 95% chance of covering demand during
the lead time. Daily demand here is one order per SKU and many zero days,
so the normal assumption is weak. The stored reorder_point and safety_stock
columns stay the policy until a person changes them.

Lead time is the shortest lead_time_days among suppliers with approved = 1.
"""

from __future__ import annotations

import math
import sqlite3
import statistics
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"
SQL_PATH = ROOT / "service_metrics.sql"

# About a 95% cycle service level under a normal-demand assumption.
Z = 1.65
WATCH = ("SKU-008", "SKU-001", "SKU-012", "SKU-006", "SKU-004")


def connect() -> sqlite3.Connection:
    if not DB_PATH.is_file():
        raise SystemExit(f"Missing database: {DB_PATH}")
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def demand_window(connection: sqlite3.Connection) -> tuple[date, date, list[date]]:
    as_of = date.fromisoformat(connection.execute("SELECT date('now')").fetchone()[0])
    start = date.fromisoformat(connection.execute("SELECT MIN(order_date) FROM sales_orders").fetchone()[0])
    days: list[date] = []
    cursor = start
    while cursor <= as_of:
        days.append(cursor)
        cursor += timedelta(days=1)
    return start, as_of, days


def daily_demand(connection: sqlite3.Connection) -> dict[tuple[str, str], int]:
    rows = connection.execute(
        """
        SELECT l.sku, o.order_date, SUM(l.qty_ordered) AS qty
        FROM order_lines l
        JOIN sales_orders o ON o.order_id = l.order_id
        GROUP BY l.sku, o.order_date
        """
    )
    return {(row["sku"], row["order_date"]): int(row["qty"]) for row in rows}


def approved_lead_time(connection: sqlite3.Connection, sku: str) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT s.id AS supplier_id, s.name AS supplier_name,
               si.lead_time_days, si.moq, si.unit_price
        FROM supplier_items si
        JOIN suppliers s ON s.id = si.supplier_id
        WHERE si.sku = ? AND s.approved = 1
        ORDER BY si.lead_time_days, si.unit_price, s.id
        LIMIT 1
        """,
        (sku,),
    ).fetchone()


def faster_unapproved(connection: sqlite3.Connection, sku: str, approved_days: int) -> sqlite3.Row | None:
    return connection.execute(
        """
        SELECT s.id AS supplier_id, s.name AS supplier_name, si.lead_time_days
        FROM supplier_items si
        JOIN suppliers s ON s.id = si.supplier_id
        WHERE si.sku = ? AND s.approved = 0 AND si.lead_time_days < ?
        ORDER BY si.lead_time_days
        LIMIT 1
        """,
        (sku, approved_days),
    ).fetchone()


def policy_row(connection: sqlite3.Connection, sku: str, days: list[date], demand: dict[tuple[str, str], int]) -> dict:
    product = connection.execute(
        """
        SELECT p.sku, p.name, p.reorder_point, p.safety_stock,
               s.on_hand, s.allocated, s.warehouse
        FROM products p
        JOIN stock_levels s ON s.sku = p.sku
        WHERE p.sku = ?
        """,
        (sku,),
    ).fetchone()
    if product is None:
        raise SystemExit(f"{sku} is missing from products or stock_levels")
    supplier = approved_lead_time(connection, sku)
    if supplier is None:
        raise SystemExit(f"{sku} has no approved supplier, so lead time is undefined")

    series = [demand.get((sku, day.isoformat()), 0) for day in days]
    average = sum(series) / len(series)
    sigma = statistics.stdev(series)
    lead = int(supplier["lead_time_days"])
    safety = Z * sigma * math.sqrt(lead)
    reorder = average * lead + safety
    available = int(product["on_hand"]) - int(product["allocated"])
    return {
        "sku": sku,
        "name": product["name"],
        "warehouse": product["warehouse"],
        "on_hand": int(product["on_hand"]),
        "allocated": int(product["allocated"]),
        "available": available,
        "units_ordered": sum(series),
        "avg_daily": average,
        "sigma_daily": sigma,
        "lead_days": lead,
        "supplier_id": supplier["supplier_id"],
        "supplier_name": supplier["supplier_name"],
        "moq": int(supplier["moq"]),
        "safety_stock": safety,
        "reorder_point": reorder,
        "safety_stock_units": math.ceil(safety),
        "reorder_point_units": math.ceil(reorder),
        "stored_safety_stock": int(product["safety_stock"]),
        "stored_reorder_point": int(product["reorder_point"]),
        "days_of_supply_on_hand": product["on_hand"] / average,
        "days_of_supply_available": available / average,
        "faster_unapproved": faster_unapproved(connection, sku, lead),
    }


def print_policy(start: date, as_of: date, rows: list[dict]) -> None:
    print(f"Demand window: {start.isoformat()} through {as_of.isoformat()} ({(as_of - start).days + 1} days)")
    print(f"Service factor Z = {Z} (about 95% cycle service, normal-demand assumption)")
    print("Lead time = shortest lead time among approved suppliers")
    print("Safety stock and reorder point below are ceiling'd to whole units.")
    print()
    header = (
        f"{'sku':<8} {'name':<12} {'wh':<10} {'on_hand':>7} {'avail':>5} "
        f"{'add':>6} {'sigma':>6} {'lead':>4} {'ss':>4} {'rop':>4} "
        f"{'stored_ss':>9} {'stored_rop':>10} {'dos_oh':>7} {'dos_av':>7}"
    )
    print(header)
    for row in rows:
        print(
            f"{row['sku']:<8} {row['name']:<12} {row['warehouse']:<10} "
            f"{row['on_hand']:>7} {row['available']:>5} "
            f"{row['avg_daily']:>6.3f} {row['sigma_daily']:>6.3f} {row['lead_days']:>4} "
            f"{row['safety_stock_units']:>4} {row['reorder_point_units']:>4} "
            f"{row['stored_safety_stock']:>9} {row['stored_reorder_point']:>10} "
            f"{row['days_of_supply_on_hand']:>7.1f} {row['days_of_supply_available']:>7.1f}"
        )
    print()
    for row in rows:
        print(
            f"{row['sku']} {row['name']}: ordered {row['units_ordered']} units in the window. "
            f"Approved source {row['supplier_id']} {row['supplier_name']}, "
            f"{row['lead_days']} days, MOQ {row['moq']}. "
            f"Unrounded safety stock {row['safety_stock']:.2f}, "
            f"unrounded reorder point {row['reorder_point']:.2f}."
        )
        faster = row["faster_unapproved"]
        if faster is not None:
            print(
                f"  {faster['supplier_id']} {faster['supplier_name']} quotes "
                f"{faster['lead_time_days']} days and is not approved. That lead time is not used."
            )
    print()


def sql_statements(script: str) -> list[str]:
    statements: list[str] = []
    for chunk in script.split(";"):
        lines = [line for line in chunk.splitlines() if not line.strip().startswith("--")]
        text = "\n".join(lines).strip()
        if text:
            statements.append(text)
    return statements


def print_service(connection: sqlite3.Connection) -> None:
    print("=== Fill rate and OTIF, from service_metrics.sql ===")
    for statement in sql_statements(SQL_PATH.read_text(encoding="utf-8")):
        found = connection.execute(statement).fetchall()
        if not found:
            continue
        columns = found[0].keys()
        print(" | ".join(columns))
        for row in found:
            print(" | ".join(str(row[column]) for column in columns))
        print()


def main() -> None:
    with connect() as connection:
        start, as_of, days = demand_window(connection)
        demand = daily_demand(connection)
        rows = [policy_row(connection, sku, days, demand) for sku in WATCH]
        print_policy(start, as_of, rows)
        print_service(connection)


if __name__ == "__main__":
    main()
