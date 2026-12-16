import sqlite3

import pytest

from src.tools.db import connect
from src.tools.general_tools import ToolFailure, calculator, web_search
from src.tools.inventory_tools import get_stock_level, list_low_stock
from src.tools.order_tools import get_order_status
from src.tools.registry import REGISTRY


def test_stock_level_gasket_is_zero():
    rows = get_stock_level("SKU-008")
    assert len(rows) == 1
    assert rows[0].warehouse == "WH-EAST"
    assert rows[0].on_hand == 0
    assert rows[0].available == 0


def test_unknown_sku_is_empty():
    assert get_stock_level("SKU-999") == []


def test_low_stock_is_sorted_and_excludes_healthy_sku():
    rows = list_low_stock()
    assert rows[0].sku == "SKU-008"
    assert rows[0].shortfall == 120
    assert "SKU-003" not in {row.sku for row in rows}


def test_order_status_backorder():
    order = get_order_status("SO-2404")
    assert order is not None
    assert order.status == "backordered"
    assert order.warehouse == "WH-EAST"
    assert order.lines


def test_order_status_unknown():
    assert get_order_status("SO-0000") is None


def test_injected_sql_does_not_run_as_sql():
    payload = "SKU-008'; DROP TABLE products;--"
    assert get_stock_level(payload) == []
    with connect() as connection:
        count = connection.execute("SELECT COUNT(*) FROM products").fetchone()[0]
    assert count == 20


def test_readonly_connection_rejects_drop_and_update():
    with connect() as connection:
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("DROP TABLE products")
        with pytest.raises(sqlite3.OperationalError):
            connection.execute("UPDATE stock_levels SET on_hand = 0")
    with connect() as connection:
        assert connection.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 20
        gasket = connection.execute(
            "SELECT on_hand FROM stock_levels WHERE sku = 'SKU-008'"
        ).fetchone()[0]
    assert gasket == 0


def test_registry_marks_inventory_tools_read():
    for name in ("get_stock_level", "list_low_stock", "get_order_status"):
        assert REGISTRY[name].access == "read"
    assert all(spec.access == "read" for spec in REGISTRY.values())


def test_calculator_and_rejected_names():
    assert calculator("(40 - 25) * 3 + 9") == 54
    with pytest.raises(ToolFailure):
        calculator("__import__('os').system('ls')")


def test_mock_search_hits_and_misses():
    assert web_search("gasket lead time")[0]["title"].startswith("Pacific")
    with pytest.raises(ToolFailure):
        web_search("quantum banana")
