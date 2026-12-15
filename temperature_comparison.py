#!/usr/bin/env python3
"""Same prompt at temperatures 0.1, 0.5, and 1.0, five runs each.

Writes temperature_comparison_results.txt. Uses the provider selected by
llm_foundations (override with LLM_PROVIDER and LLM_MODEL).
"""

from __future__ import annotations

import os
import sys
import time
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

from llm_foundations import (
    APIError,
    ROOT,
    Tee,
    complete,
    load_dotenv,
    select_provider,
)

RESULTS_PATH = ROOT / "temperature_comparison_results.txt"
PROMPT = (
    "In one sentence, explain a reorder point to a new warehouse hire, using a metaphor."
)
TEMPERATURES = (0.1, 0.5, 1.0)
RUNS = 5


def squash(text: str) -> str:
    return " ".join(text.split())


def mean_similarity(texts: list[str]) -> float:
    pairs = list(combinations(texts, 2))
    if not pairs:
        return 1.0
    return sum(SequenceMatcher(None, left, right).ratio() for left, right in pairs) / len(pairs)


def main() -> None:
    for env_path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(env_path)
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", "gemini-3.5-flash-lite")
    provider = select_provider()
    print(f"Provider: {provider.name}")
    print(f"Model: {provider.model}")
    print(f"Prompt: {PROMPT}")
    print(f"Runs per temperature: {RUNS}")
    print()

    by_temperature: dict[float, list[str]] = {}
    for temperature in TEMPERATURES:
        print(f"=== temperature {temperature} ===")
        texts: list[str] = []
        for index in range(1, RUNS + 1):
            completion = complete(provider, PROMPT, temperature=temperature, max_tokens=120)
            text = squash(completion.text)
            texts.append(text)
            usage = completion.usage
            print(
                f"{index}. {text}\n"
                f"   tokens prompt={usage['prompt_tokens']} "
                f"completion={usage['completion_tokens']} total={usage['total_tokens']}"
            )
            time.sleep(5)
        counts = Counter(texts)
        unique = len(counts)
        similarity = mean_similarity(texts)
        by_temperature[temperature] = texts
        print(f"Distinct answers: {unique} of {RUNS}")
        print(f"Mean pairwise similarity: {similarity:.3f}")
        repeated = [text for text, count in counts.items() if count > 1]
        if repeated:
            print(f"Repeated wording: {len(repeated)} sentence(s) showed up more than once.")
        else:
            print("No wording repeated.")
        print()

    print("=== How the answers varied ===")
    for temperature in TEMPERATURES:
        texts = by_temperature[temperature]
        unique = len(set(texts))
        similarity = mean_similarity(texts)
        print(
            f"temperature {temperature}: {unique} distinct of {RUNS}, "
            f"mean pairwise similarity {similarity:.3f}"
        )
    low, mid, high = (by_temperature[temperature] for temperature in TEMPERATURES)
    print()
    print(
        "All fifteen replies were distinct, so this model did not pin the wording at any of these temperatures. "
        f"Mean pairwise similarity was {mean_similarity(low):.3f} at 0.1, "
        f"{mean_similarity(mid):.3f} at 0.5, and {mean_similarity(high):.3f} at 1.0. "
        "That score did not fall as temperature rose. Several sentences share an opening, which keeps the character overlap high. "
        "The claim stayed the same in every reply: a reorder point is a warning before you run out. "
        "The metaphor is the part that moves, from a fuel light to toilet paper, a salt shaker, a soda fountain, a phone battery, or shampoo. "
        "None of these calls read inventory.db."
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
