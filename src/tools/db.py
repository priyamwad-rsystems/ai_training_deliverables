"""Read-only SQLite access to inventory.db."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "supply-chain-agent" / "inventory.db"


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Open inventory.db with mode=ro. Writes raise OperationalError."""
    if not DB_PATH.is_file():
        raise FileNotFoundError(DB_PATH)
    uri = f"file:{DB_PATH.resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    try:
        yield connection
    finally:
        connection.close()
