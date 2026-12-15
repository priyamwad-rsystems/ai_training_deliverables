from __future__ import annotations

from memory_bot.config import KEEP_RECENT_TURNS, SUMMARY_TOKEN_LIMIT
from memory_bot.llm_util import chat, count_tokens

SUMMARY_SYSTEM = """\
You compress warehouse chat history for later turns. Keep SKU ids, warehouses, numbers,
open decisions, and user preferences. Drop greetings and filler. Write plain prose, not JSON.\
"""


def format_transcript(messages: list[dict[str, str]], summary: str | None) -> str:
    parts: list[str] = []
    if summary:
        parts.append(f"Earlier summary:\n{summary}\n")
    for item in messages:
        parts.append(f"{item['role'].upper()}: {item['content']}")
    return "\n".join(parts)


def should_summarize(messages: list[dict[str, str]], summary: str | None) -> bool:
    return count_tokens(format_transcript(messages, summary)) > SUMMARY_TOKEN_LIMIT


def summarize_history(
    messages: list[dict[str, str]],
    prior_summary: str | None,
) -> tuple[str, list[dict[str, str]]]:
    """Fold older turns into a new summary; return summary and the recent turns to keep."""
    keep = KEEP_RECENT_TURNS * 2
    if len(messages) <= keep:
        older, recent = messages, []
    else:
        older, recent = messages[:-keep], messages[-keep:]
    blob = format_transcript(older, prior_summary)
    user = f"Compress this history for context storage.\n\n{blob}"
    text, _ = chat(SUMMARY_SYSTEM, [{"role": "user", "content": user}], max_tokens=500)
    return text.strip(), recent


def build_context_messages(
    messages: list[dict[str, str]],
    summary: str | None,
) -> list[dict[str, str]]:
    """Messages actually sent to the model after compression."""
    if summary or should_summarize(messages, summary):
        return messages[-KEEP_RECENT_TURNS * 2 :]
    return list(messages)