#!/usr/bin/env python3
"""LangGraph SqliteSaver: interrupt at approval, resume in a second run.

    PYTHONPATH=. uv run --project supply-chain-agent python checkpoint_demo.py start
    PYTHONPATH=. uv run --project supply-chain-agent python checkpoint_demo.py resume
"""

from __future__ import annotations

import sqlite3
import sys
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from llm_foundations import Tee

from memory_bot.config import CHECKPOINT_DB, DATA_DIR, ROOT

RESULTS = ROOT / "checkpoint_demo_results.txt"
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"
THREAD_ID = "week1-day3-shortage-draft"


class State(TypedDict):
    risks: list[dict]
    approved: bool
    draft: str


def list_risks(_: State) -> dict:
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    with sqlite3.connect(uri, uri=True) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT p.sku, p.name, s.warehouse, p.reorder_point - s.on_hand AS shortfall
            FROM products p
            JOIN stock_levels s ON s.sku = p.sku
            WHERE s.on_hand < p.reorder_point
            ORDER BY shortfall DESC
            LIMIT 5
            """
        ).fetchall()
    return {"risks": [dict(row) for row in rows]}


def approval(state: State) -> dict:
    payload = {
        "message": "Approve drafting a shortage list from these risks? (does not send a PO)",
        "risks": state["risks"],
    }
    choice = interrupt(payload)
    return {"approved": str(choice).strip().lower() == "approved"}


def draft_list(state: State) -> dict:
    lines = ["Shortage draft for human review (not sent):"]
    for row in state["risks"]:
        lines.append(f"- {row['sku']} {row['name']} at {row['warehouse']} short {row['shortfall']}")
    return {"draft": "\n".join(lines)}


def build_graph():
    graph = StateGraph(State)
    graph.add_node("list_risks", list_risks)
    graph.add_node("approval", approval)
    graph.add_node("draft", draft_list)
    graph.add_edge(START, "list_risks")
    graph.add_edge("list_risks", "approval")
    graph.add_edge("approval", "draft")
    graph.add_edge("draft", END)
    return graph


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    mode = sys.argv[1] if len(sys.argv) > 1 else "start"
    config = {"configurable": {"thread_id": THREAD_ID}}
    builder = build_graph()
    with SqliteSaver.from_conn_string(str(CHECKPOINT_DB)) as memory:
        app = builder.compile(checkpointer=memory)
        if mode == "start":
            result = app.invoke({"risks": [], "approved": False, "draft": ""}, config)
            print("Interrupted. Snapshot:")
            print(result)
            print(f"Checkpoint: {CHECKPOINT_DB} thread={THREAD_ID}")
            print("Resume with: checkpoint_demo.py resume")
            return
        if mode == "resume":
            result = app.invoke(Command(resume="approved"), config)
            print("Resumed. Final state:")
            print(result)
            return
        raise SystemExit("Usage: checkpoint_demo.py start|resume")


if __name__ == "__main__":
    tee = Tee(RESULTS)
    sys.stdout = tee
    try:
        main()
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS}", file=sys.stderr)