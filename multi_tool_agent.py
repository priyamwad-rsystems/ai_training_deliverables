#!/usr/bin/env python3
"""Agent that picks calculator, weather, search, or inventory tools.

Failures are retried, then returned as a fallback the model must tell the user about.
Every call is appended to data/tool_trace.jsonl and rendered to tool_trace.html.
"""

from __future__ import annotations

import json
import os
import sys
import time

from llm_foundations import APIError, ROOT, Tee, complete, load_dotenv, select_provider
from pydantic import BaseModel

from src.tools.general_tools import ToolFailure
from src.tools.registry import REGISTRY, require
from src.tools.trace import record, write_view

RESULTS = ROOT / "multi_tool_agent_results.txt"
RETRIES = 2

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "action": {"type": "STRING", "enum": ["tool", "final"]},
        "name": {"type": "STRING"},
        "args_json": {"type": "STRING"},
        "answer": {"type": "STRING"},
    },
    "required": ["action", "name", "args_json", "answer"],
}


class Step(BaseModel):
    action: str
    name: str = ""
    args_json: str = "{}"
    answer: str = ""


def invoke(name: str, args: dict) -> object:
    spec = require(name)
    if spec.access != "read":
        raise ToolFailure(f"{name} is marked {spec.access} and this agent only runs read tools.")
    last: Exception | None = None
    for attempt in range(1, RETRIES + 2):
        started = time.perf_counter()
        try:
            output = spec.fn(**args)
            record(name, args, output, (time.perf_counter() - started) * 1000, True, attempt=attempt)
            return output
        except (ToolFailure, OSError, TimeoutError, json.JSONDecodeError) as error:
            last = error
            record(
                name,
                args,
                None,
                (time.perf_counter() - started) * 1000,
                False,
                error=str(error),
                attempt=attempt,
            )
            time.sleep(0.3)
    return {
        "ok": False,
        "fallback": (
            f"{name} failed after {RETRIES + 1} attempts. "
            f"Last error: {last}. Tell the user the tool did not return data."
        ),
    }


def catalog() -> str:
    return "\n".join(f"- {spec.name} ({spec.access}): {spec.description}" for spec in REGISTRY.values())


def ask(provider, user: str) -> Step:
    prompt = (
        "You are a tool-using assistant. Pick one tool or give the final answer.\n"
        "Reply as JSON. Use action=tool with name and args_json, or action=final with answer.\n"
        "Do not invent stock numbers. If a tool result has ok=false, the final answer must say the tool failed.\n\n"
        f"Tools:\n{catalog()}\n\n"
        f"{user}"
    )
    completion = complete(provider, prompt, temperature=0, max_tokens=400, response_schema=SCHEMA)
    return Step.model_validate(json.loads(completion.text))


def run_query(provider, question: str) -> str:
    print(f"=== {question} ===")
    step = ask(provider, f"Question: {question}")
    if step.action == "final":
        print(step.answer)
        print()
        return step.answer
    args = json.loads(step.args_json or "{}")
    print(f"tool {step.name} {args}")
    try:
        result = invoke(step.name, args)
    except TypeError as error:
        result = {"ok": False, "fallback": f"Bad arguments for {step.name}: {error}"}
        record(step.name, args, None, 0, False, error=str(error))
    rendered = json.dumps(result, default=_dump)
    follow = ask(
        provider,
        f"Question: {question}\nTool {step.name} returned:\n{rendered}\nWrite the final answer for the user.",
    )
    print(follow.answer)
    print()
    return follow.answer


def _dump(value: object) -> object:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if isinstance(value, list):
        return [_dump(item) for item in value]
    raise TypeError(type(value))


def main() -> None:
    for path in (ROOT / ".env", ROOT / "__pycache__" / ".env"):
        load_dotenv(path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    print(f"Provider: {provider.name} {provider.model}")
    print(f"Tools: {', '.join(REGISTRY)}")
    print()
    questions = [
        "What is (40 - 25) * 3 + 9?",
        "What is the current temperature in Pune?",
        "Search for the approved gasket supplier lead time.",
        "What is the on-hand quantity of SKU-008?",
        "Which SKUs are below their reorder point? Name the SKU with the largest shortfall.",
        "What is the status of sales order SO-2404?",
        "What is the weather in NotARealCityZZZ?",
    ]
    for question in questions:
        run_query(provider, question)
        time.sleep(5)
    view = write_view()
    print(f"Trace view: {view}")


if __name__ == "__main__":
    tee = Tee(RESULTS)
    sys.stdout = tee
    try:
        main()
    except APIError as error:
        print("The API call failed.")
        print(error)
        raise SystemExit(1) from None
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS}", file=sys.stderr)
