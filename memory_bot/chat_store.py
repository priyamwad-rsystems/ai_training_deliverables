from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from memory_bot.config import CHAT_DB, DATA_DIR


def _utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(CHAT_DB) as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS session_meta (
                user_id TEXT PRIMARY KEY,
                summary TEXT,
                updated_at TEXT NOT NULL
            );
            """
        )


@contextmanager
def connect():
    init_db()
    connection = sqlite3.connect(CHAT_DB)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def add_message(user_id: str, role: str, content: str) -> None:
    with connect() as connection:
        connection.execute(
            "INSERT INTO messages (user_id, role, content, created_at) VALUES (?, ?, ?, ?)",
            (user_id, role, content, _utc()),
        )


def list_messages(user_id: str) -> list[dict[str, str]]:
    with connect() as connection:
        rows = connection.execute(
            "SELECT role, content FROM messages WHERE user_id = ? ORDER BY id",
            (user_id,),
        ).fetchall()
    return [{"role": row["role"], "content": row["content"]} for row in rows]


def get_summary(user_id: str) -> str | None:
    with connect() as connection:
        row = connection.execute(
            "SELECT summary FROM session_meta WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    if row is None or row["summary"] is None:
        return None
    return row["summary"]


def set_summary(user_id: str, summary: str) -> None:
    with connect() as connection:
        connection.execute(
            """
            INSERT INTO session_meta (user_id, summary, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET summary = excluded.summary, updated_at = excluded.updated_at
            """,
            (user_id, summary, _utc()),
        )


def clear_user(user_id: str) -> None:
    with connect() as connection:
        connection.execute("DELETE FROM messages WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM session_meta WHERE user_id = ?", (user_id,))