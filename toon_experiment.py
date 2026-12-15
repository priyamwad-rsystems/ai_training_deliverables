#!/usr/bin/env python3
"""Token count for the same 10 low-stock rows as JSON and as TOON.

TOON here is the tabular form from spec 4.4: one header names the fields,
then one row per object. A second pair nests a supplier list under each SKU.
That outer list is not tabular, so the TOON is list form. Writes
toon_experiment_results.txt.

    python3 toon_experiment.py
"""

from __future__ import annotations

import json
import os
import sqlite3
import sys

from llm_foundations import APIError, ROOT, Tee, load_dotenv, post_json, select_provider

RESULTS_PATH = ROOT / "toon_experiment_results.txt"
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"


def low_stock(limit: int = 10) -> list[dict]:
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        found = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand, p.reorder_point,
                   p.reorder_point - s.on_hand AS shortfall
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            ORDER BY shortfall DESC, p.sku
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [dict(row) for row in found]


def quotes_for(skus: list[str]) -> dict[str, list[dict]]:
    placeholders = ",".join("?" for _ in skus)
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        found = connection.execute(
            f"""
            SELECT si.sku, su.name AS supplier, su.approved, si.lead_time_days
            FROM supplier_items si
            JOIN suppliers su ON su.id = si.supplier_id
            WHERE si.sku IN ({placeholders})
            ORDER BY si.sku, si.lead_time_days, su.name
            """,
            skus,
        ).fetchall()
    grouped: dict[str, list[dict]] = {sku: [] for sku in skus}
    for row in found:
        grouped[row["sku"]].append(
            {
                "supplier": row["supplier"],
                "approved": row["approved"],
                "lead_time_days": row["lead_time_days"],
            }
        )
    return grouped


def tabular_toon(key: str, rows: list[dict]) -> str:
    """Uniform objects, primitive columns. Header once, then one line per row."""
    if not rows:
        return f"{key}[0]:\n"
    fields = list(rows[0])
    header = f"{key}[{len(rows)}]{{{','.join(fields)}}}:"
    lines = [",".join(str(row[field]) for field in fields) for row in rows]
    indented = "\n".join(f"  {line}" for line in lines)
    return f"{header}\n{indented}\n"


def nested_toon(rows: list[dict], quotes: dict[str, list[dict]]) -> str:
    """List form. The supplier array keeps this from being one flat table."""
    lines = [f"low_stock[{len(rows)}]:"]
    for row in rows:
        lines.append(f"  - sku: {row['sku']}")
        lines.append(f"    name: {row['name']}")
        offers = quotes[row["sku"]]
        lines.append(f"    quotes[{len(offers)}]{{supplier,approved,lead_time_days}}:")
        for offer in offers:
            lines.append(
                f"      {offer['supplier']},{offer['approved']},{offer['lead_time_days']}"
            )
    return "\n".join(lines) + "\n"


def count_tokens(provider, text: str) -> int | None:
    url = provider.url.format(model=provider.model).replace(":generateContent", ":countTokens")
    key = os.environ[provider.key_env]
    if "?" in url:
        url = f"{url}&key={key}"
    else:
        url = f"{url}?key={key}"
    body = post_json(
        url,
        {"Content-Type": "application/json"},
        {"contents": [{"parts": [{"text": text}]}]},
    )
    total = body.get("totalTokens")
    return int(total) if total is not None else None


def show(label: str, text: str, tokens: int | None) -> None:
    print(f"--- {label} ---")
    print(text.rstrip())
    print()
    if tokens is None:
        print(f"characters={len(text)} tokens=not counted")
    else:
        print(f"characters={len(text)} tokens={tokens}")
    print()


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    rows = low_stock(10)
    flat_json = json.dumps({"low_stock": rows}, indent=2) + "\n"
    flat_json_compact = json.dumps({"low_stock": rows}, separators=(",", ":")) + "\n"
    flat_toon = tabular_toon("low_stock", rows)
    nested_quotes = quotes_for([row["sku"] for row in rows[:3]])
    nested_rows = [
        {"sku": row["sku"], "name": row["name"], "quotes": nested_quotes[row["sku"]]}
        for row in rows[:3]
    ]
    nested_json = json.dumps({"low_stock": nested_rows}, indent=2) + "\n"
    nested = nested_toon(rows[:3], nested_quotes)
    irregular = {
        "decision": {
            "sku": "SKU-008",
            "shortfall": 120,
            "quotes": [
                {"supplier": "Pacific Seals", "approved": 1, "lead_time_days": 6},
                {
                    "supplier": "Unverified Parts Co",
                    "approved": 0,
                    "lead_time_days": 3,
                    "blocked_reason": "approved flag is 0",
                },
            ],
            "open_po": {"id": "PO-5001", "qty": 500, "duplicates_pending": ["PA-001"]},
        }
    }
    irregular_json = json.dumps(irregular, indent=2) + "\n"
    irregular_compact = json.dumps(irregular, separators=(",", ":")) + "\n"
    irregular_toon = """\
decision:
  sku: SKU-008
  shortfall: 120
  quotes[2]:
    - supplier: Pacific Seals
      approved: 1
      lead_time_days: 6
    - supplier: Unverified Parts Co
      approved: 0
      lead_time_days: 3
      blocked_reason: approved flag is 0
  open_po:
    id: PO-5001
    qty: 500
    duplicates_pending[1]: PA-001
"""

    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print("Token counts are countTokens on this model, not a character estimate.")
    print("The flat table is the 10 largest shortfalls. Shortfall 0 is at the reorder point.")
    print()

    pairs = (
        ("Flat JSON", flat_json),
        ("Flat JSON compact", flat_json_compact),
        ("Flat TOON", flat_toon),
        ("Nested JSON", nested_json),
        ("Nested TOON", nested),
        ("Irregular JSON", irregular_json),
        ("Irregular JSON compact", irregular_compact),
        ("Irregular TOON", irregular_toon),
    )
    counted: dict[str, int | None] = {}
    for label, text in pairs:
        try:
            tokens = count_tokens(provider, text)
        except APIError as error:
            print(f"{label} count failed: {error}")
            tokens = None
        counted[label] = tokens
        show(label, text, tokens)

    flat_json_tokens = counted["Flat JSON"]
    flat_compact_tokens = counted["Flat JSON compact"]
    flat_toon_tokens = counted["Flat TOON"]
    nested_json_tokens = counted["Nested JSON"]
    nested_toon_tokens = counted["Nested TOON"]
    irregular_json_tokens = counted["Irregular JSON"]
    irregular_compact_tokens = counted["Irregular JSON compact"]
    irregular_toon_tokens = counted["Irregular TOON"]
    print("=== Comparison ===")
    if flat_json_tokens and flat_toon_tokens:
        saved = flat_json_tokens - flat_toon_tokens
        print(
            f"Flat table against indented JSON: TOON is {flat_toon_tokens} tokens, JSON is {flat_json_tokens}. "
            f"TOON is {saved} tokens shorter, {saved / flat_json_tokens:.0%} less than the JSON."
        )
    if flat_compact_tokens and flat_toon_tokens:
        saved = flat_compact_tokens - flat_toon_tokens
        print(
            f"Flat table against compact JSON: TOON is {flat_toon_tokens} tokens, JSON is {flat_compact_tokens}. "
            f"Difference: {saved} tokens."
        )
    if nested_json_tokens and nested_toon_tokens:
        delta = nested_json_tokens - nested_toon_tokens
        print(
            f"Nested supplier lists: TOON is {nested_toon_tokens} tokens, JSON is {nested_json_tokens} "
            f"({delta} tokens apart). Each quote list is still a uniform table, so the inner rows stay short."
        )
    if irregular_json_tokens and irregular_toon_tokens:
        delta = irregular_json_tokens - irregular_toon_tokens
        compact_note = ""
        if irregular_compact_tokens:
            compact_note = (
                f" Compact JSON for the same document is {irregular_compact_tokens} tokens."
            )
        print(
            f"Irregular decision: TOON is {irregular_toon_tokens} tokens, indented JSON is {irregular_json_tokens} "
            f"({delta} tokens apart).{compact_note} "
            "The quotes do not share fields, so the field names cannot be declared once."
        )
    print(
        "The saving shows up on a uniform list: one header, then rows. "
        "A nested decision with uneven quote fields does not get that header, so keep it in JSON."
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
