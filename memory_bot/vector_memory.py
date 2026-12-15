from __future__ import annotations

import uuid
from datetime import datetime, timezone

import chromadb
from chromadb.api.types import Documents, EmbeddingFunction, Embeddings
from pydantic import BaseModel, Field

from memory_bot.config import CHROMA_DIR, MEMORY_TOP_K
from memory_bot.llm_util import embed_texts
from memory_bot.pii import contains_pii

FACT_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "facts": {
            "type": "ARRAY",
            "items": {"type": "STRING"},
        }
    },
    "required": ["facts"],
}

EXTRACT_SYSTEM = """\
Extract durable user preferences from the message only. Examples: default warehouse, report format, role.
Return an empty facts array when nothing should be remembered. Do not store stock counts or order numbers.\
"""


class GeminiEmbedding(EmbeddingFunction[Documents]):
    def __call__(self, input: Documents) -> Embeddings:
        return embed_texts(list(input))


class UserFact(BaseModel):
    text: str = Field(min_length=1, max_length=240)


def _client() -> chromadb.PersistentClient:
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def collection():
    client = _client()
    return client.get_or_create_collection(
        name="user_facts",
        embedding_function=GeminiEmbedding(),
        metadata={"hnsw:space": "cosine"},
    )


def store_facts(user_id: str, facts: list[str]) -> list[str]:
    stored: list[str] = []
    coll = collection()
    now = datetime.now(timezone.utc).isoformat()
    for fact in facts:
        reason = contains_pii(fact)
        if reason:
            continue
        UserFact(text=fact)
        coll.upsert(
            ids=[f"{user_id}:{uuid.uuid4().hex}"],
            documents=[fact],
            metadatas=[{"user_id": user_id, "created_at": now}],
        )
        stored.append(fact)
    return stored


def retrieve_facts(user_id: str, query: str, top_k: int = MEMORY_TOP_K) -> list[str]:
    coll = collection()
    if coll.count() == 0:
        return []
    try:
        hits = coll.get(where={"user_id": user_id}, include=[])
        if not hits.get("ids"):
            return []
    except Exception:
        return []
    results = coll.query(
        query_texts=[query],
        n_results=top_k,
        where={"user_id": user_id},
    )
    docs = results.get("documents") or [[]]
    return [doc for doc in docs[0] if doc]


def list_facts(user_id: str) -> list[str]:
    coll = collection()
    try:
        got = coll.get(where={"user_id": user_id}, include=["documents"])
    except Exception:
        return []
    documents = got.get("documents") or []
    return list(documents)


def clear_user(user_id: str) -> None:
    coll = collection()
    try:
        got = coll.get(where={"user_id": user_id})
        ids = got.get("ids") or []
        if ids:
            coll.delete(ids=ids)
    except Exception:
        return


def extract_and_store(user_id: str, message: str, assistant: str) -> list[str]:
    from memory_bot.llm_util import chat_json

    if contains_pii(message):
        return []
    payload = chat_json(
        EXTRACT_SYSTEM,
        f"User message:\n{message}\n\nAssistant reply:\n{assistant}",
        FACT_SCHEMA,
    )
    facts = payload.get("facts") or []
    clean = [str(item).strip() for item in facts if str(item).strip()]
    return store_facts(user_id, clean)