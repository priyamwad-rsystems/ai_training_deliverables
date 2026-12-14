import sqlite3

import pytest
from fastapi.testclient import TestClient

from app import app, connect

client = TestClient(app)


def test_get_stock_returns_available_quantity() -> None:
    response = client.get("/stock/SKU-001")

    assert response.status_code == 200
    assert response.json() == {
        "sku": "SKU-001",
        "name": "Hex Bolt",
        "locations": [
            {
                "warehouse": "WH-EAST",
                "on_hand": 40,
                "allocated": 25,
                "available": 15,
                "reorder_point": 100,
            }
        ],
    }


def test_get_stock_unknown_sku_is_not_found() -> None:
    response = client.get("/stock/SKU-MISSING")

    assert response.status_code == 404
    assert response.json() == {"detail": "SKU not found"}


def test_get_order_returns_header_and_lines() -> None:
    response = client.get("/orders/SO-2404")

    assert response.status_code == 200
    body = response.json()
    assert body["order_id"] == "SO-2404"
    assert body["customer_id"] == "C-1002"
    assert body["order_date"] == "2026-12-11"
    assert body["promised_date"] == "2026-12-19"
    assert body["delivered_date"] is None
    assert body["status"] == "backordered"
    assert body["warehouse"] == "WH-EAST"
    assert body["lines"] == [
        {"line_no": 1, "sku": "SKU-008", "qty_ordered": 15, "qty_shipped": 0}
    ]
    assert "email" not in response.text
    assert "phone" not in response.text


def test_readonly_connection_rejects_writes() -> None:
    with connect() as connection:
        sku = connection.execute(
            "SELECT sku FROM v_stock WHERE sku = 'SKU-001'"
        ).fetchone()
        assert sku["sku"] == "SKU-001"
        with pytest.raises(sqlite3.OperationalError, match="readonly database"):
            connection.execute(
                "UPDATE products SET name = 'tampered' WHERE sku = 'SKU-001'"
            )
        name = connection.execute(
            "SELECT name FROM products WHERE sku = 'SKU-001'"
        ).fetchone()
        assert name["name"] == "Hex Bolt"


def test_get_order_unknown_id_is_not_found() -> None:
    response = client.get("/orders/SO-MISSING")

    assert response.status_code == 404
    assert response.json() == {"detail": "Order not found"}
