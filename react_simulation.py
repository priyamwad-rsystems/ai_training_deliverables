#!/usr/bin/env python3
"""ReAct loop for stockout risk and the shortest approved lead time.

The model only writes Thought, Action, and Action Input. This script runs the
two tools against inventory.db and pastes the result back as Observation.
Writes react_simulation_results.txt.

    uv run --project supply-chain-agent python react_simulation.py
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import time

from llm_foundations import APIError, ROOT, Tee, complete, load_dotenv, select_provider

RESULTS_PATH = ROOT / "react_simulation_results.txt"
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"
PROMPT_PATH = ROOT / "prompts" / "react_planner.md"
QUESTION = (
    "Which SKUs are at risk of stockout this week, "
    "and which supplier has the shortest lead time for each?"
)
MAX_TURNS = 6


def connect() -> sqlite3.Connection:
    if not DB_PATH.is_file():
        raise SystemExit(f"Missing database: {DB_PATH}")
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def list_stockout_risks() -> list[dict]:
    with connect() as connection:
        found = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, s.on_hand, p.reorder_point,
                   p.reorder_point - s.on_hand AS shortfall
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE s.on_hand < p.reorder_point
            ORDER BY shortfall DESC, p.sku
            """
        ).fetchall()
    return [dict(row) for row in found]


def supplier_quotes(skus: list[str]) -> list[dict]:
    if not skus:
        return []
    placeholders = ",".join("?" for _ in skus)
    with connect() as connection:
        found = connection.execute(
            f"""
            SELECT si.sku, su.name AS supplier, su.approved, si.lead_time_days, si.moq
            FROM supplier_items si
            JOIN suppliers su ON su.id = si.supplier_id
            WHERE si.sku IN ({placeholders})
            ORDER BY si.sku, su.approved DESC, si.lead_time_days, su.name
            """,
            skus,
        ).fetchall()
    return [dict(row) for row in found]


def approved_choice(quotes: list[dict]) -> dict[str, dict | None]:
    """Shortest approved lead time per SKU. None when every quote is unapproved."""
    by_sku: dict[str, list[dict]] = {}
    for quote in quotes:
        by_sku.setdefault(quote["sku"], []).append(quote)
    chosen: dict[str, dict | None] = {}
    for sku, rows in by_sku.items():
        approved = [row for row in rows if row["approved"] == 1]
        if not approved:
            chosen[sku] = None
            continue
        chosen[sku] = min(approved, key=lambda row: (row["lead_time_days"], row["supplier"]))
    return chosen


def run_tool(name: str, payload: dict) -> str:
    if name == "list_stockout_risks":
        return json.dumps(list_stockout_risks())
    if name == "supplier_quotes":
        skus = payload.get("skus")
        if not isinstance(skus, list) or not all(isinstance(sku, str) for sku in skus):
            return json.dumps({"error": "supplier_quotes expects {\"skus\": [\"SKU-000\"]}"})
        return json.dumps(supplier_quotes(skus))
    return json.dumps({"error": f"unknown tool {name}"})


def first_json_object(text: str) -> tuple[dict | None, str | None]:
    start = text.find("{")
    if start < 0:
        return {}, None
    depth = 0
    for index, char in enumerate(text[start:], start=start):
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                raw = text[start : index + 1]
                try:
                    loaded = json.loads(raw)
                except json.JSONDecodeError:
                    return None, "Action Input was not JSON."
                if not isinstance(loaded, dict):
                    return None, "Action Input must be a JSON object."
                return loaded, None
    return None, "Action Input was not JSON."


def parse_turn(text: str) -> dict:
    """An Action is executed even if the model also writes a Final Answer.

    The final answer only counts on a turn that does not call a tool. Otherwise
    the model would be answering before the observation exists.
    """
    action = re.search(r"Action:\s*([A-Za-z_]+)", text)
    final = re.search(r"Final Answer:\s*(.*)\Z", text, re.S)
    parsed: dict = {"final": None, "action": None, "payload": None, "error": None}
    if action:
        payload, error = first_json_object(text[action.end() :])
        parsed["action"] = action.group(1)
        parsed["payload"] = payload
        parsed["error"] = error
        return parsed
    if final:
        parsed["final"] = final.group(1).strip()
        return parsed
    parsed["error"] = "The turn had no Action and no Final Answer."
    return parsed


def score(answer: str, risks: list[dict], quotes: list[dict]) -> list[str]:
    """Lines the final answer still owes us. Empty means the choices match the tools."""
    choice = approved_choice(quotes)
    gaps = []
    for risk in risks:
        sku = risk["sku"]
        if sku not in answer:
            gaps.append(f"{sku} missing from the final answer")
            continue
        start = answer.find(sku)
        window = answer[start : start + 400]
        picked = choice.get(sku)
        if picked is None:
            if not re.search(r"no approved|not approved|none approved|blocked", window, re.I):
                gaps.append(f"{sku} has no approved supplier and the answer does not say so")
            continue
        if picked["supplier"] not in window:
            gaps.append(f"{sku} should name {picked['supplier']}")
        if str(picked["lead_time_days"]) not in window:
            gaps.append(f"{sku} should include lead time {picked['lead_time_days']}")
    if re.search(r"Unverified Parts Co", answer) and not re.search(
        r"blocked|not approved|unapproved|do not|don't", answer, re.I
    ):
        gaps.append("Unverified Parts Co appears without a block")
    return gaps


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    risks = list_stockout_risks()
    quotes = supplier_quotes([row["sku"] for row in risks])

    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print(f"Question: {QUESTION}")
    print("Tools run in this process against inventory.db. The model does not see the database.")
    print("The next turn is shown a fixed thought line plus the real action and observation.")
    print("Some other wordings of that thought make this model return MALFORMED_RESPONSE.")
    print()

    history = f"{prompt}\n\nQuestion: {QUESTION}\n"
    final = None
    for turn in range(1, MAX_TURNS + 1):
        print(f"=== Turn {turn} ===")
        text = ""
        completion = None
        for _ in range(3):
            completion = complete(provider, history, temperature=0, max_tokens=900)
            text = completion.text.strip()
            if text:
                break
            print(
                f"empty completion finish={completion.finish_reason} "
                f"usage={completion.usage}. Retrying."
            )
            time.sleep(5)
        if completion is None or not text:
            print("The model returned no text.")
            break
        print(text)
        print(
            f"tokens prompt={completion.usage['prompt_tokens']} "
            f"completion={completion.usage['completion_tokens']} "
            f"finish={completion.finish_reason}"
        )
        parsed = parse_turn(text)
        if parsed["final"]:
            final = parsed["final"]
            print()
            break
        if parsed["error"] or not parsed["action"]:
            observation = json.dumps({"error": parsed["error"] or "no action"})
            history += f"\nAction: unknown\nAction Input: {{}}\nObservation: {observation}\n"
        else:
            observation = run_tool(parsed["action"], parsed["payload"] or {})
            history += (
                "\nThought: I need the list.\n"
                f"Action: {parsed['action']}\n"
                f"Action Input: {json.dumps(parsed['payload'] or {})}\n"
                f"Observation: {observation}\n"
            )
        print("Observation:")
        print(observation)
        print()
        time.sleep(5)

    print("=== Score against the tool results ===")
    if final is None:
        print(f"No Final Answer within {MAX_TURNS} turns.")
        return
    gaps = score(final, risks, quotes)
    print(f"At-risk SKUs from the tool: {len(risks)}")
    if gaps:
        print("Gaps:")
        for gap in gaps:
            print(f"- {gap}")
    else:
        print("Every at-risk SKU names the shortest approved supplier, or says none is approved.")
        print("Unverified Parts Co is not chosen.")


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
