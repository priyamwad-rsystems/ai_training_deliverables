"""Print SKUs whose on-hand quantity is below the reorder point."""

import csv
from pathlib import Path

from models import Product, StockLevel

INVENTORY_PATH = Path(__file__).with_name("inventory.csv")


def read_inventory(path: Path) -> list[tuple[Product, StockLevel]]:
    """Load each CSV row as a product and the stock held for that SKU."""
    with path.open(newline="", encoding="utf-8") as handle:
        rows: list[tuple[Product, StockLevel]] = []
        for raw in csv.DictReader(handle):
            product = Product(
                sku=raw["sku"],
                name=raw["name"],
                unit_cost=raw["unit_cost"],
                reorder_point=raw["reorder_point"],
            )
            stock = StockLevel(
                sku=raw["sku"],
                warehouse=raw["warehouse"],
                on_hand=raw["on_hand"],
            )
            rows.append((product, stock))
    return rows


def skus_below_reorder_point(rows: list[tuple[Product, StockLevel]]) -> list[str]:
    """Return SKUs in file order where on-hand is strictly below the reorder point."""
    return [
        product.sku
        for product, stock in rows
        if stock.on_hand < product.reorder_point
    ]


def main(path: Path = INVENTORY_PATH) -> None:
    for sku in skus_below_reorder_point(read_inventory(path)):
        print(sku)


if __name__ == "__main__":
    main()
