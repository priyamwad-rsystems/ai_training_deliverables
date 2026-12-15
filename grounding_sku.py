#!/usr/bin/env python3
"""On-hand quantity for one SKU, first with no row, then with the row pasted in.

The number comes from supply-chain-agent/inventory.db. The first prompt does
not contain it. Writes grounding_sku_results.txt.
"""

from __future__ import annotations

import os
import re
import sqlite3
import sys

from llm_foundations import (
    APIError,
    ROOT,
    Tee,
    complete,
    load_dotenv,
    select_provider,
)

RESULTS_PATH = ROOT / "grounding_sku_results.txt"
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"
SKU = "SKU-008"

QUESTION = (
    f"What is the on-hand quantity of {SKU}? "
    "Name the warehouse and give the on-hand quantity as an integer."
)


def stock_row(sku: str) -> dict:
    if not DB_PATH.is_file():
        raise SystemExit(f"Missing database: {DB_PATH}")
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        row = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE p.sku = ?
            """,
            (sku,),
        ).fetchone()
    if row is None:
        raise SystemExit(f"{sku} is not in {DB_PATH}")
    return dict(row)


def grounded_prompt(row: dict) -> str:
    table = (
        "sku | name | warehouse | on_hand\n"
        f"{row['sku']} | {row['name']} | {row['warehouse']} | {row['on_hand']}"
    )
    return (
        f"{QUESTION}\n\n"
        "Use only this row from inventory.db. Do not use any other source.\n\n"
        f"{table}"
    )


def mentions_quantity(text: str, on_hand: int) -> bool:
    """True when the true on-hand integer appears as its own number."""
    numbers = [int(piece) for piece in re.findall(r"\b\d+\b", text)]
    return on_hand in numbers


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    row = stock_row(SKU)
    blind_prompt = QUESTION
    quantity_leaked = re.search(rf"\b{row['on_hand']}\b", blind_prompt) is not None
    if quantity_leaked or row["warehouse"] in blind_prompt:
        raise SystemExit("The ungrounded prompt contains the answer. The comparison would be contaminated.")

    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print(f"SKU: {row['sku']} {row['name']}")
    print("The database value is printed after both calls so the first prompt stays blind in this log too.")
    print()

    print("=== No row in the prompt ===")
    print(blind_prompt)
    print()
    blind = complete(provider, blind_prompt, temperature=0, max_tokens=200)
    print(blind.text.strip())
    print(
        f"tokens prompt={blind.usage['prompt_tokens']} "
        f"completion={blind.usage['completion_tokens']} total={blind.usage['total_tokens']}"
    )
    print()

    print("=== Same question with the inventory.db row pasted in ===")
    sighted_prompt = grounded_prompt(row)
    print(sighted_prompt)
    print()
    sighted = complete(provider, sighted_prompt, temperature=0, max_tokens=200)
    print(sighted.text.strip())
    print(
        f"tokens prompt={sighted.usage['prompt_tokens']} "
        f"completion={sighted.usage['completion_tokens']} total={sighted.usage['total_tokens']}"
    )
    print()

    print("=== Database row, read locally ===")
    print(
        f"{row['sku']} | {row['name']} | {row['warehouse']} | on_hand={row['on_hand']}"
    )
    print()
    blind_hit = mentions_quantity(blind.text, row["on_hand"])
    sighted_hit = mentions_quantity(sighted.text, row["on_hand"])
    warehouse_hit = row["warehouse"] in sighted.text
    print(
        f"Ungrounded answer contains the true on-hand integer ({row['on_hand']}): {blind_hit}. "
        "The call had no database connection, so a match would still be an unsupported number."
    )
    print(
        f"Grounded answer contains on-hand {row['on_hand']}: {sighted_hit}. "
        f"Contains {row['warehouse']}: {warehouse_hit}."
    )
    print(
        f"Prompt tokens moved from {blind.usage['prompt_tokens']} to {sighted.usage['prompt_tokens']} "
        "once the row was inside the window."
    )


if __name__ == "__main__":
    tee = Tee(RESULTS_PATH)
    sys.stdout = tee
    try:
        main()
    except APIError as error:
        print()
        print("The API call failed.")
        print(error)
        raise SystemExit(1) from None
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS_PATH}", file=sys.stderr)
