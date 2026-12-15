#!/usr/bin/env python3
"""Drive the conversation summarizer past 2,000 tokens."""

from __future__ import annotations

import sys

from llm_foundations import ROOT, Tee

from memory_bot.llm_util import count_tokens
from memory_bot.summarizer import format_transcript, should_summarize, summarize_history

RESULTS = ROOT / "summarizer_results.txt"

def main() -> None:
    messages: list[dict[str, str]] = []
    summary: str | None = None
    fired = False
    before = after = 0
    for turn in range(1, 55):
        role = "user" if turn % 2 else "assistant"
        if turn == 1:
            content = "My default warehouse is WH-EAST. Send weekly shortage reports as CSV."
        elif turn == 2:
            content = "Noted. I will use WH-EAST and CSV for your shortage reports."
        else:
            sku = f"SKU-{(turn % 12) + 1:03d}"
            content = (
                f"Turn {turn}: review {sku} at WH-EAST and WH-WEST, reorder point, shortfall, "
                f"and whether PO-5001 already covers the SKU. No purchase order will be sent."
            )
        messages.append({"role": role, "content": content})
        tokens = count_tokens(format_transcript(messages, summary))
        print(f"turn {turn}: transcript_tokens={tokens} messages={len(messages)}")
        if not fired and should_summarize(messages, summary):
            before = tokens
            print("--- compressing ---")
            summary, recent = summarize_history(messages, summary)
            after = count_tokens(format_transcript(recent, summary))
            print(f"summary_chars={len(summary)} tokens_after={after}")
            fired = True
    print()
    if not fired:
        print("Compression did not trigger; increase turns or lower limit in config.")
        return
    print(f"Tokens before summary: {before}")
    print(f"Tokens after summary (summary + last turns): {after}")
    probe = "Which warehouse did I say is my default?"
    print(f"Probe question: {probe}")
    print("The summary above should still mention WH-EAST and CSV.")


if __name__ == "__main__":
    tee = Tee(RESULTS)
    sys.stdout = tee
    try:
        main()
    finally:
        sys.stdout = tee.stdout
        tee.close()
    print(f"Wrote {RESULTS}", file=sys.stderr)