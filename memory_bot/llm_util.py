"""Thin Gemini helpers shared by the memory bot."""

from __future__ import annotations

import json
import os
from typing import Any

from llm_foundations import ROOT, APIError, complete, load_dotenv, post_json, select_provider

from memory_bot.config import CHAT_MODEL, EMBED_MODEL


def _load_keys() -> None:
    for path in (ROOT / ".env", ROOT / "__pycache__" / ".env", ROOT / "supply-chain-agent" / ".env"):
        load_dotenv(path)


def chat_provider():
    _load_keys()
    os.environ.setdefault("LLM_PROVIDER", "gemini")
    os.environ.setdefault("LLM_MODEL", CHAT_MODEL)
    return select_provider()


def count_tokens(text: str, model: str = CHAT_MODEL) -> int:
    _load_keys()
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        return max(1, len(text) // 4)
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:countTokens?key={key}"
    try:
        body = post_json(url, {"Content-Type": "application/json"}, {"contents": [{"parts": [{"text": text}]}]})
        return int(body.get("totalTokens", max(1, len(text) // 4)))
    except APIError:
        return max(1, len(text) // 4)


def embed_texts(texts: list[str], model: str = EMBED_MODEL) -> list[list[float]]:
    _load_keys()
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if not key:
        raise APIError("GEMINI_API_KEY is required for embeddings.")
    vectors: list[list[float]] = []
    for text in texts:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:embedContent?key={key}"
        body = post_json(
            url,
            {"Content-Type": "application/json"},
            {"content": {"parts": [{"text": text}]}},
        )
        vectors.append(body["embedding"]["values"])
    return vectors


def chat(
    system: str,
    messages: list[dict[str, str]],
    temperature: float = 0,
    max_tokens: int = 600,
    response_schema: dict | None = None,
) -> tuple[str, dict[str, int]]:
    """messages: list of {role: user|assistant, content: str}."""
    provider = chat_provider()
    blocks = [f"System instructions:\n{system.strip()}\n\nConversation:"]
    for item in messages:
        role = item["role"].capitalize()
        blocks.append(f"{role}: {item['content']}")
    blocks.append("Assistant:")
    prompt = "\n".join(blocks)
    completion = complete(provider, prompt, temperature=temperature, max_tokens=max_tokens, response_schema=response_schema)
    return completion.text.strip(), completion.usage


def chat_json(system: str, user: str, schema: dict) -> dict[str, Any]:
    text, _ = chat(system, [{"role": "user", "content": user}], max_tokens=300, response_schema=schema)
    return json.loads(text)