"""Local state (SQLite in state/) - device-side storage.

Same logical schema as replica/schema.sql (Postgres on the customer
server): settings (chosen brain provider + per-provider config), chat
history, and - since S05 (replica-build) - calendar events and money
records. Full entity store arrives with replica-backend.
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
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    start_at REAL NOT NULL,
                    end_at REAL,
                    date_only TEXT,
                    reminder_min INTEGER NOT NULL DEFAULT 15,
                    source TEXT NOT NULL DEFAULT 'manual',
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS money_records (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL CHECK (kind IN ('income','expense','plan')),
                    amount_minor INTEGER NOT NULL CHECK (amount_minor >= 0),
                    currency TEXT NOT NULL DEFAULT 'USD',
                    category TEXT NOT NULL DEFAULT 'other',
                    note TEXT,
                    occurred_on TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_at);
                CREATE INDEX IF NOT EXISTS idx_money_date ON money_records(occurred_on DESC);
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

    # --- calendar events (S05) ---------------------------------------------
    def add_event(self, title: str, start_at: float, end_at: float | None,
                  date_only: str | None, reminder_min: int = 15,
                  source: str = "manual") -> dict:
        ev = {
            "id": str(uuid.uuid4()),
            "title": title,
            "start_at": start_at,
            "end_at": end_at,
            "date_only": date_only,
            "reminder_min": reminder_min,
            "source": source,
        }
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO events(id, title, start_at, end_at, date_only, "
                "reminder_min, source, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (ev["id"], title, start_at, end_at, date_only,
                 reminder_min, source, now, now),
            )
        return ev

    def list_events(self, start_ts: float, end_ts: float) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, start_at, end_at, date_only, reminder_min, source "
                "FROM events WHERE start_at >= ? AND start_at < ? ORDER BY start_at ASC",
                (start_ts, end_ts),
            ).fetchall()
        return [dict(r) for r in rows]

    def overlapping_events(self, start_at: float, end_at: float) -> list[dict]:
        """Timed events whose [start_at, end_at) intersects the given span."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, start_at, end_at, date_only, reminder_min, source "
                "FROM events "
                "WHERE end_at IS NOT NULL AND start_at < ? AND end_at > ? "
                "ORDER BY start_at ASC",
                (end_at, start_at),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_event(self, event_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            return cur.rowcount > 0

    # --- money records (S05) -----------------------------------------------
    def add_money(self, kind: str, amount_minor: int, currency: str,
                  category: str, note: str | None, occurred_on: str) -> dict:
        rec = {
            "id": str(uuid.uuid4()),
            "kind": kind,
            "amount_minor": amount_minor,
            "currency": currency,
            "category": category,
            "note": note,
            "occurred_on": occurred_on,
        }
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO money_records(id, kind, amount_minor, currency, "
                "category, note, occurred_on, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (rec["id"], kind, amount_minor, currency, category, note,
                 occurred_on, now, now),
            )
        return rec

    def list_money(self, start_on: str, end_on: str, limit: int = 200,
                   currency: str | None = None) -> list[dict]:
        clause = ""
        params: list = [start_on, end_on]
        if currency:
            clause = " AND currency = ?"
            params.append(str(currency).upper())
        params.append(limit)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, kind, amount_minor, currency, category, note, occurred_on "
                "FROM money_records WHERE occurred_on >= ? AND occurred_on <= ?" + clause + " "
                "ORDER BY occurred_on DESC, created_at DESC LIMIT ?",
                params,
            ).fetchall()
        return [dict(r) for r in rows]

    def list_currencies(self, start_on: str, end_on: str) -> list[str]:
        """Distinct currencies present in a period (for filter tabs)."""
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT DISTINCT currency FROM money_records "
                "WHERE occurred_on >= ? AND occurred_on <= ? ORDER BY currency ASC",
                (start_on, end_on),
            ).fetchall()
        return [(r["currency"] or "USD") for r in rows]

    def delete_money(self, record_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM money_records WHERE id = ?", (record_id,))
            return cur.rowcount > 0

    def money_totals(self, start_on: str, end_on: str,
                     currency: str | None = None) -> dict:
        """Per-kind sums per category, grouped by currency.

        Amounts in different currencies are NEVER summed together: the
        legacy top-level fields hold the (single-currency) totals when a
        currency filter is given, and by_currency always carries the
        honest per-currency breakdown.
        """
        clause = ""
        params: list = [start_on, end_on]
        if currency:
            clause = " AND currency = ?"
            params.append(str(currency).upper())
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT kind, currency, category, "
                "SUM(amount_minor) AS total, COUNT(*) AS n "
                "FROM money_records WHERE occurred_on >= ? AND occurred_on <= ?" + clause + " "
                "GROUP BY kind, currency, category",
                params,
            ).fetchall()
        totals = {"income": 0, "expense": 0, "plan": 0,
                  "by_category": {"income": {}, "expense": {}, "plan": {}},
                  "by_currency": {}}
        for r in rows:
            cur = r["currency"] or "USD"
            amount = int(r["total"] or 0)
            totals[r["kind"]] += amount
            totals["by_category"].setdefault(r["kind"], {})[r["category"]] = {
                "total_minor": totals["by_category"].get(r["kind"], {}).get(
                    r["category"], {}).get("total_minor", 0) + amount,
                "count": totals["by_category"].get(r["kind"], {}).get(
                    r["category"], {}).get("count", 0) + int(r["n"] or 0)}
            group = totals["by_currency"].setdefault(cur, {
                "income": 0, "expense": 0, "plan": 0,
                "by_category": {"income": {}, "expense": {}, "plan": {}}})
            group[r["kind"]] += amount
            group["by_category"].setdefault(r["kind"], {})[r["category"]] = {
                "total_minor": group["by_category"].get(r["kind"], {}).get(
                    r["category"], {}).get("total_minor", 0) + amount,
                "count": group["by_category"].get(r["kind"], {}).get(
                    r["category"], {}).get("count", 0) + int(r["n"] or 0)}
        for group in totals["by_currency"].values():
            group["balance_minor"] = group["income"] - group["expense"]
        totals["balance_minor"] = totals["income"] - totals["expense"]
        totals["currencies"] = sorted(totals["by_currency"].keys())
        return totals
