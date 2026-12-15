from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from memory_bot import bot, chat_store, vector_memory

STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Memory bot")


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=4000)


class ChatResponse(BaseModel):
    reply: str
    facts_stored: list[str]
    summary_active: bool


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(body: ChatRequest) -> ChatResponse:
    try:
        result = bot.turn(body.user_id.strip(), body.message.strip())
    except Exception as error:  # noqa: BLE001 — surface API errors to the UI
        raise HTTPException(status_code=502, detail=str(error)) from error
    return ChatResponse(
        reply=result["reply"],
        facts_stored=result["facts_stored"],
        summary_active=result["summary_active"],
    )


@app.get("/memory")
def memory(user_id: str) -> dict:
    if not user_id.strip():
        raise HTTPException(status_code=400, detail="user_id is required")
    uid = user_id.strip()
    return {
        "user_id": uid,
        "facts": vector_memory.list_facts(uid),
        "summary": chat_store.get_summary(uid),
        "message_count": len(chat_store.list_messages(uid)),
    }


@app.delete("/memory")
def forget(user_id: str) -> dict:
    if not user_id.strip():
        raise HTTPException(status_code=400, detail="user_id is required")
    uid = user_id.strip()
    vector_memory.clear_user(uid)
    chat_store.clear_user(uid)
    return {"user_id": uid, "cleared": True}