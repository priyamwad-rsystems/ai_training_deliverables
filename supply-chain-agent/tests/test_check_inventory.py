import csv
from pathlib import Path

from check_inventory import INVENTORY_PATH, main, read_inventory, skus_below_reorder_point

HEADER = "sku,name,unit_cost,reorder_point,warehouse,on_hand"


def _write_inventory(path: Path, lines: list[str]) -> None:
    path.write_text(HEADER + "\n" + "\n".join(lines) + "\n", encoding="utf-8")


def test_flags_skus_with_on_hand_under_reorder_point(tmp_path: Path) -> None:
    path = tmp_path / "inventory.csv"
    _write_inventory(
        path,
        [
            "SKU-A,Bolt,0.10,10,WH-EAST,4",
            "SKU-B,Nut,0.05,5,WH-EAST,0",
            "SKU-C,Washer,0.02,8,WH-WEST,8",
        ],
    )

    assert skus_below_reorder_point(read_inventory(path)) == ["SKU-A", "SKU-B"]


def test_ignores_skus_at_or_above_reorder_point(tmp_path: Path) -> None:
    path = tmp_path / "inventory.csv"
    _write_inventory(
        path,
        [
            "SKU-EQ,Rod,1.00,30,WH-WEST,30",
            "SKU-HI,Pipe,2.00,40,WH-CENTRAL,55",
        ],
    )

    assert skus_below_reorder_point(read_inventory(path)) == []


def test_inventory_csv_prints_skus_below_reorder_point(capsys) -> None:
    with INVENTORY_PATH.open(newline="", encoding="utf-8") as handle:
        row_count = sum(1 for _ in csv.DictReader(handle))
    assert row_count == 20

    main()

    assert capsys.readouterr().out.splitlines() == [
        "SKU-001",
        "SKU-004",
        "SKU-006",
        "SKU-008",
        "SKU-010",
        "SKU-012",
        "SKU-015",
        "SKU-017",
        "SKU-019",
    ]
