"""Product and warehouse stock models."""

from pydantic import BaseModel, field_validator


def reject_negative_quantity(value: int) -> int:
    """Reject a stock or reorder quantity below zero. Zero is allowed."""
    if value < 0:
        raise ValueError("quantity must be non-negative")
    return value


class Product(BaseModel):
    sku: str
    name: str
    unit_cost: float
    reorder_point: int

    @field_validator("reorder_point")
    @classmethod
    def reorder_point_must_be_non_negative(cls, value: int) -> int:
        return reject_negative_quantity(value)


class StockLevel(BaseModel):
    sku: str
    warehouse: str
    on_hand: int

    @field_validator("on_hand")
    @classmethod
    def on_hand_must_be_non_negative(cls, value: int) -> int:
        return reject_negative_quantity(value)
