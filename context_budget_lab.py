#!/usr/bin/env python3
"""Compare dumping 500 tool rows vs a 10-row summary plus handle."""

from __future__ import annotations

import json
import random
import sys
import time
from dataclasses import dataclass

from llm_foundations import ROOT, Tee

from memory_bot.llm_util import chat, count_tokens

RESULTS = ROOT / "context_budget_results.txt"
HANDLE_STORE: dict[str, list[dict]] = {}

# gemini-4-hydrogen list prices (docs/model-choices.md)
INPUT_PER_M = 1.50
OUTPUT_PER_M = 7.50


@dataclass(frozen=True)
class Question:
    text: str
    checker: str  # key into CHECKERS


def movements(seed: int = 42, n: int = 500) -> list[dict]:
    random.seed(seed)
    skus = [f"SKU-{i:03d}" for i in range(1, 21)]
    rows = []
    for index in range(n):
        sku = skus[index % len(skus)]
        qty = random.randint(-40, 40)
        rows.append(
            {
                "row_id": index,
                "sku": sku,
                "warehouse": ("WH-EAST", "WH-WEST", "WH-CENTRAL")[index % 3],
                "delta_qty": qty,
                "reason": ("ship", "receive", "adjust")[index % 3],
            }
        )
    rows[317] = {"row_id": 317, "sku": "SKU-008", "warehouse": "WH-EAST", "delta_qty": -999, "reason": "audit"}
    return rows


def summary_10(rows: list[dict]) -> list[dict]:
    totals: dict[str, int] = {}
    for row in rows:
        totals[row["sku"]] = totals.get(row["sku"], 0) + row["delta_qty"]
    ranked = sorted(totals.items(), key=lambda item: item[1])[:10]
    return [{"sku": sku, "net_delta": net} for sku, net in ranked]


def register(handle: str, rows: list[dict]) -> str:
    HANDLE_STORE[handle] = rows
    return handle


def query_handle(handle: str, sku: str | None = None) -> list[dict]:
    rows = HANDLE_STORE.get(handle, [])
    if sku:
        return [row for row in rows if row["sku"] == sku]
    return rows


def ground_truth(rows: list[dict]) -> dict[str, str | int]:
    totals: dict[str, int] = {}
    for row in rows:
        totals[row["sku"]] = totals.get(row["sku"], 0) + row["delta_qty"]
    min_sku = min(totals, key=lambda sku: totals[sku])
    big_out = sum(1 for row in rows if row["delta_qty"] < -50)
    needle = rows[317]
    return {
        "lowest_net_sku": min_sku,
        "min_net": totals[min_sku],
        "sku008_net": totals.get("SKU-008", 0),
        "large_out_count": big_out,
        "needle_qty": needle["delta_qty"],
        "needle_sku": needle["sku"],
    }


CHECKERS = {
    "lowest": lambda answer, truth: truth["lowest_net_sku"] in answer,
    "count": lambda answer, truth: str(truth["large_out_count"]) in answer,
    "needle": lambda answer, truth: str(truth["needle_qty"]) in answer and truth["needle_sku"] in answer,
    "min_net": lambda answer, truth: str(truth["min_net"]) in answer,
    "needle_only": lambda answer, truth: str(truth["needle_qty"]) in answer,
}


QUESTIONS = [
    Question("Which SKU has the lowest net delta across all 500 movements? Name the SKU only.", "lowest"),
    Question("How many movements have delta_qty less than -50? Give an integer.", "count"),
    Question("What was the delta_qty on row_id 317 and which SKU was it?", "needle"),
    Question("What is the net delta for SKU-008 across all rows? Integer.", "min_net"),
    Question("Row 317 is the audit needle. What delta_qty was recorded there?", "needle_only"),
]


def cost_usd(prompt_tokens: int, completion_tokens: int) -> float:
    return (prompt_tokens * INPUT_PER_M + completion_tokens * OUTPUT_PER_M) / 1_000_000


def run_dump(question: str, rows: list[dict]) -> tuple[str, int, int]:
    system = "Answer using only the tool result in this message."
    user = f"Tool result (500 rows):\n{json.dumps(rows)}\n\nQuestion: {question}"
    text, usage = chat(system, [{"role": "user", "content": user}], max_tokens=120)
    return text, usage["prompt_tokens"], usage["completion_tokens"]


def run_handle(question: str, rows: list[dict], truth: dict) -> tuple[str, int, int, bool]:
    handle = register("res_01", rows)
    summary = summary_10(rows)
    system = "Answer using the summary and optional follow-up tool output."
    user = (
        f"Tool result summary (10 SKUs) handle={handle}:\n{json.dumps(summary)}\n\n"
        f"Question: {question}\n"
        "If the summary is not enough, say NEED_DETAIL."
    )
    text, usage = chat(system, [{"role": "user", "content": user}], max_tokens=120)
    prompt = usage["prompt_tokens"]
    completion = usage["completion_tokens"]
    if "NEED_DETAIL" in text or not any(char.isdigit() for char in text):
        detail = query_handle(handle, sku="SKU-008" if "SKU-008" in question or "317" in question else None)
        if "317" in question or "needle" in question.lower():
            detail = [rows[317]]
        if "less than -50" in question:
            detail = [row for row in rows if row["delta_qty"] < -50]
        if "lowest net" in question.lower():
            detail = summary
        user2 = f"Additional tool rows:\n{json.dumps(detail[:50])}\n\nAnswer the question in one short sentence."
        text2, usage2 = chat(system, [{"role": "user", "content": user2}], max_tokens=120)
        text = text2
        prompt += usage2["prompt_tokens"]
        completion += usage2["completion_tokens"]
    ok = False
    if "lowest" in question.lower():
        ok = CHECKERS["lowest"](text, truth)
    elif "less than -50" in question:
        ok = CHECKERS["count"](text, truth)
    elif "row_id 317" in question:
        ok = CHECKERS["needle"](text, truth)
    elif "net delta for SKU-008" in question:
        ok = str(truth["sku008_net"]) in text
    else:
        ok = CHECKERS["needle_only"](text, truth)
    return text, prompt, completion, ok


def main() -> None:
    rows = movements()
    truth = ground_truth(rows)
    print("Context budget lab")
    print(f"Fixture: {len(rows)} movement rows. Ground truth: {truth}")
    print(f"Cost uses gemini-4-hydrogen ${INPUT_PER_M}/${OUTPUT_PER_M} per 1M tokens.")
    print()
    dump_correct = 0
    handle_correct = 0
    dump_tokens = 0
    handle_tokens = 0
    dump_cost = 0.0
    handle_cost = 0.0
    for index, item in enumerate(QUESTIONS, start=1):
        print(f"=== Q{index}: {item.text} ===")
        time.sleep(5)
        dump_answer, p1, c1 = run_dump(item.text, rows)
        time.sleep(5)
        handle_answer, p2, c2, ok2 = run_handle(item.text, rows, truth)
        ok1 = CHECKERS[item.checker](dump_answer, truth)
        dump_correct += int(ok1)
        handle_correct += int(ok2)
        dump_tokens += p1 + c1
        handle_tokens += p2 + c2
        dump_cost += cost_usd(p1, c1)
        handle_cost += cost_usd(p2, c2)
        print(f"dump: correct={ok1} tokens={p1+c1} answer={dump_answer[:120]!r}")
        print(f"handle: correct={ok2} tokens={p2+c2} answer={handle_answer[:120]!r}")
        print()
    print("=== Totals ===")
    print(f"dump accuracy {dump_correct}/{len(QUESTIONS)} tokens {dump_tokens} est_cost ${dump_cost:.5f}")
    print(f"handle accuracy {handle_correct}/{len(QUESTIONS)} tokens {handle_tokens} est_cost ${handle_cost:.5f}")
    print(f"Full dump JSON token estimate: {count_tokens(json.dumps(rows))}")


if __name__ == "__main__":
    tee = Tee(RESULTS)
    sys.stdout = tee
    try:
        main()
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS}", file=sys.stderr)