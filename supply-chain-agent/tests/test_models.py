import pytest
from pydantic import ValidationError

from models import Product, StockLevel


def test_product_accepts_zero_reorder_point() -> None:
    product = Product(sku="SKU-1", name="Bolt", unit_cost=0.25, reorder_point=0)
    assert product.reorder_point == 0


def test_product_rejects_negative_reorder_point() -> None:
    with pytest.raises(ValidationError, match="quantity must be non-negative"):
        Product(sku="SKU-1", name="Bolt", unit_cost=0.25, reorder_point=-1)


def test_stock_level_accepts_zero_on_hand() -> None:
    level = StockLevel(sku="SKU-1", warehouse="WH-A", on_hand=0)
    assert level.on_hand == 0


def test_stock_level_rejects_negative_on_hand() -> None:
    with pytest.raises(ValidationError, match="quantity must be non-negative"):
        StockLevel(sku="SKU-1", warehouse="WH-A", on_hand=-3)
