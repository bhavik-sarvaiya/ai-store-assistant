"""Open the store database, creating and seeding it on first use."""

from __future__ import annotations

import os
import sqlite3
from datetime import date
from pathlib import Path

from .seed import seed

DEFAULT_DB_PATH = Path.home() / ".store-mcp" / "store.db"


def db_path() -> Path:
    return Path(os.environ.get("STORE_DB_PATH", DEFAULT_DB_PATH))


def connect(path: Path | str | None = None, reset: bool = False) -> sqlite3.Connection:
    path = Path(path) if path else db_path()
    if reset and path.exists():
        path.unlink()
    is_new = str(path) == ":memory:" or not path.exists()
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    if is_new:
        seed(conn, today=date.today())
    return conn
