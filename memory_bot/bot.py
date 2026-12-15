from __future__ import annotations

from memory_bot import chat_store, summarizer, vector_memory
from memory_bot.llm_util import chat

BASE_SYSTEM = """\
You are a supply-chain assistant for one warehouse company. Answer from tools and from remembered preferences.
You do not send purchase orders. You do not change reorder points.\
"""


def system_prompt(user_id: str, query: str, summary: str | None) -> str:
    facts = vector_memory.retrieve_facts(user_id, query)
    lines = [BASE_SYSTEM]
    if facts:
        lines.append("Remembered preferences for this user:")
        lines.extend(f"- {fact}" for fact in facts)
    if summary:
        lines.append(f"Compressed earlier conversation:\n{summary}")
    return "\n\n".join(lines)


def turn(user_id: str, message: str) -> dict:
    chat_store.add_message(user_id, "user", message)
    summary = chat_store.get_summary(user_id)
    history = chat_store.list_messages(user_id)

    if summarizer.should_summarize(history, summary):
        new_summary, _recent = summarizer.summarize_history(history, summary)
        chat_store.set_summary(user_id, new_summary)
        summary = new_summary

    context = summarizer.build_context_messages(history, summary)
    reply, usage = chat(system_prompt(user_id, message, summary), context)
    chat_store.add_message(user_id, "assistant", reply)
    stored = vector_memory.extract_and_store(user_id, message, reply)
    return {
        "reply": reply,
        "usage": usage,
        "summary_active": bool(summary),
        "facts_stored": stored,
    }