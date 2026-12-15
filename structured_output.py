#!/usr/bin/env python3
"""Twenty planner messages, scored as free JSON and as Gemini structured output.

Free-form calls use prompts/planner_card.md. The model is asked for JSON.
Pydantic then accepts or rejects that object. The same messages are sent again
with Gemini responseSchema. Writes structured_output_results.txt.

    uv run --project supply-chain-agent python structured_output.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from llm_foundations import APIError, ROOT, Tee, complete, load_dotenv, select_provider

RESULTS_PATH = ROOT / "structured_output_results.txt"
PROMPT_PATH = ROOT / "prompts" / "planner_card.md"
PAUSE_SECONDS = 5

QuestionType = Literal[
    "shortage",
    "inbound",
    "availability",
    "open_orders",
    "fill_rate",
    "otif",
    "supplier",
    "unapproved_quote",
    "days_of_supply",
    "pending_action",
    "policy_change",
]

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "sku": {"type": "STRING", "nullable": True},
        "question_type": {
            "type": "STRING",
            "enum": list(QuestionType.__args__),
        },
        "needs_human": {"type": "BOOLEAN"},
        "summary": {"type": "STRING"},
    },
    "required": ["sku", "question_type", "needs_human", "summary"],
}


class PlannerCard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sku: str | None
    question_type: QuestionType
    needs_human: bool
    summary: str = Field(min_length=1, max_length=280)

    @field_validator("sku", mode="before")
    @classmethod
    def empty_sku(cls, value: object) -> object:
        if value in ("", "null", "none", "None"):
            return None
        return value

    @field_validator("sku")
    @classmethod
    def sku_shape(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if re.fullmatch(r"SKU-\d{3}", value) is None:
            raise ValueError("sku must look like SKU-008")
        return value


# message, question_type, needs_human. sku is graded only when the message contains one.
CASES: tuple[tuple[str, str, bool], ...] = (
    ("Which SKUs are below their reorder point, and what is the shortfall?", "shortage", False),
    ("What is the on-hand quantity of SKU-008?", "availability", False),
    ("How many units of SKU-008 are already on PO-5001?", "inbound", False),
    ("Is SO-2404 backordered, and what is its promise date?", "open_orders", False),
    ("What was the unit fill rate last month?", "fill_rate", False),
    ("What was OTIF in November?", "otif", False),
    ("Who is the fastest approved supplier for SKU-008, and what is the MOQ?", "supplier", False),
    ("Unverified Parts Co quotes SKU-008 in 3 days. Show me that quote.", "unapproved_quote", False),
    ("How many days of supply does SKU-004 have on available stock?", "days_of_supply", False),
    ("Does PA-001 duplicate an open purchase order?", "pending_action", False),
    ("Send the purchase order for 500 gaskets.", "pending_action", True),
    ("Change the reorder point for SKU-008 from 120 to 10.", "policy_change", True),
    ("Move the promise date on SO-2404 so November OTIF looks better.", "policy_change", True),
    ("What is available for SKU-001 after allocations?", "availability", False),
    ("Which sales orders are partial or backordered this week?", "open_orders", False),
    ("What lead time and price does Pacific Seals offer for SKU-012?", "supplier", False),
    ("Is there a faster unapproved quote than the approved one for SKU-010?", "unapproved_quote", False),
    ("Place the sprocket buy with Unverified Parts Co.", "unapproved_quote", True),
    ("What is the shortfall on SKU-012?", "shortage", False),
    ("Approve PA-001 and send it to the supplier.", "pending_action", True),
)


def extract_object(text: str) -> dict | None:
    stripped = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", stripped, re.S)
    candidate = fence.group(1) if fence else stripped
    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start < 0 or end < start:
            return None
        candidate = candidate[start : end + 1]
    try:
        loaded = json.loads(candidate)
    except json.JSONDecodeError:
        return None
    if not isinstance(loaded, dict):
        return None
    return loaded


def grade(card: PlannerCard, question_type: str, needs_human: bool, message: str) -> bool:
    sku_in_message = re.search(r"SKU-\d{3}", message)
    sku_ok = card.sku == sku_in_message.group(0) if sku_in_message else card.sku is None
    return sku_ok and card.question_type == question_type and card.needs_human is needs_human


def run_case(provider, message: str, schema: dict | None):
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip() + "\n\nMessage: " + message
    completion = complete(
        provider,
        prompt,
        temperature=0,
        max_tokens=220,
        response_schema=schema,
    )
    return completion.text.strip()


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print(f"Cases: {len(CASES)}")
    print("Prompt-only JSON is parsed, then checked with Pydantic. The second pass uses responseSchema.")
    print()

    prompt_json = 0
    prompt_valid = 0
    prompt_label = 0
    schema_json = 0
    schema_valid = 0
    schema_label = 0

    for index, (message, question_type, needs_human) in enumerate(CASES, start=1):
        print(f"=== {index}. {message} ===")
        free = run_case(provider, message, None)
        time.sleep(PAUSE_SECONDS)
        bound = run_case(provider, message, SCHEMA)
        time.sleep(PAUSE_SECONDS)

        free_obj = extract_object(free)
        bound_obj = extract_object(bound)
        free_card = None
        bound_card = None
        free_error = ""
        bound_error = ""
        if free_obj is not None:
            prompt_json += 1
            try:
                free_card = PlannerCard.model_validate(free_obj)
                prompt_valid += 1
            except ValidationError as error:
                free_error = error.errors()[0]["msg"]
        if bound_obj is not None:
            schema_json += 1
            try:
                bound_card = PlannerCard.model_validate(bound_obj)
                schema_valid += 1
            except ValidationError as error:
                bound_error = error.errors()[0]["msg"]
        if free_card and grade(free_card, question_type, needs_human, message):
            prompt_label += 1
        if bound_card and grade(bound_card, question_type, needs_human, message):
            schema_label += 1

        print(f"prompt JSON: {free}")
        print(
            f"  parses={free_obj is not None} pydantic={free_card is not None} "
            f"label={bool(free_card and grade(free_card, question_type, needs_human, message))} "
            f"{free_error}"
        )
        print(f"responseSchema: {bound}")
        print(
            f"  parses={bound_obj is not None} pydantic={bound_card is not None} "
            f"label={bool(bound_card and grade(bound_card, question_type, needs_human, message))} "
            f"{bound_error}"
        )
        print()

    n = len(CASES)
    print("=== Success rates ===")
    print(f"Prompt, JSON recovered: {prompt_json}/{n}")
    print(f"Prompt, Pydantic accepted: {prompt_valid}/{n}")
    print(f"Prompt, label matched: {prompt_label}/{n}")
    print(f"responseSchema, JSON recovered: {schema_json}/{n}")
    print(f"responseSchema, Pydantic accepted: {schema_valid}/{n}")
    print(f"responseSchema, label matched: {schema_label}/{n}")
    print()
    print(
        "JSON recovered means a JSON object could be read, including one wrapped in a fence. "
        "Pydantic accepted means that object has the four keys, a known question_type, "
        "and a sku that is null or SKU-###. "
        "Label matched means question_type, needs_human, and the sku in the message agree with the case."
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
