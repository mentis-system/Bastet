"""Local state (SQLite in state/) - device-side storage.

Same logical schema as replica/schema.sql (Postgres on the customer
server); here only what the vertical slice needs: settings (chosen brain
provider + per-provider config) and chat history. Full entity store
arrives with replica-backend.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import uuid
from pathlib import Path


class State:
    def __init__(self, state_dir: Path) -> None:
        state_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = state_dir / "bastet.db"
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    provider TEXT,
                    created_at REAL NOT NULL
                );
                """
            )

    # --- settings ---------------------------------------------------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO settings(key, value, updated_at) VALUES (?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at",
                (key, value, time.time()),
            )

    def get_json_setting(self, key: str, default: dict | None = None) -> dict:
        raw = self.get_setting(key, "")
        if not raw:
            return default or {}
        try:
            return json.loads(raw)
        except ValueError:
            return default or {}

    def set_json_setting(self, key: str, value: dict) -> None:
        self.set_setting(key, json.dumps(value, ensure_ascii=False))

    # --- chat history -----------------------------------------------------
    def add_message(self, role: str, text: str, provider: str | None = None) -> dict:
        msg = {
            "id": str(uuid.uuid4()),
            "role": role,
            "text": text,
            "provider": provider,
            "created_at": time.time(),
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO chat_messages(id, role, text, provider, created_at) VALUES (?, ?, ?, ?, ?)",
                (msg["id"], role, text, provider, msg["created_at"]),
            )
        return msg

    def history(self, limit: int = 20) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, role, text, provider, created_at FROM chat_messages "
                "ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in reversed(rows)]

    def clear_history(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM chat_messages")
