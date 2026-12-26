"""Local state (SQLite in state/) - device-side storage.

Same logical schema as replica/schema.sql (Postgres on the customer
server): settings (chosen brain provider + per-provider config), chat
history, calendar events and money records (S05), memory notes with
supersede chains (S10/F05). Full entity store arrives with
replica-backend.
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
                CREATE TABLE IF NOT EXISTS memory_notes (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'fact'
                        CHECK (kind IN ('fact','preference','context')),
                    source TEXT NOT NULL DEFAULT 'manual'
                        CHECK (source IN ('voice','chat','manual')),
                    supersedes_id TEXT REFERENCES memory_notes(id) ON DELETE SET NULL,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reminders (
                    id TEXT PRIMARY KEY,
                    text TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'reminder'
                        CHECK (kind IN ('reminder','alarm','timer')),
                    fire_at REAL NOT NULL,
                    repeat TEXT NOT NULL DEFAULT 'none'
                        CHECK (repeat IN ('none','daily','weekly')),
                    source TEXT NOT NULL DEFAULT 'manual'
                        CHECK (source IN ('voice','chat','manual')),
                    created_at REAL NOT NULL,
                    fired_at REAL,
                    active INTEGER NOT NULL DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS tasks (
                    id TEXT PRIMARY KEY,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending','planning','in_progress','waiting_confirmation','completed','failed','stopped')),
                    plan_json TEXT NOT NULL DEFAULT '[]',
                    current_step INTEGER NOT NULL DEFAULT 0,
                    journal_json TEXT NOT NULL DEFAULT '[]',
                    results_json TEXT NOT NULL DEFAULT '[]',
                    settings_json TEXT NOT NULL DEFAULT '{}',
                    project_path TEXT,
                    source TEXT NOT NULL DEFAULT 'manual'
                        CHECK (source IN ('voice','chat','manual')),
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS client_notes (
                    id TEXT PRIMARY KEY,
                    client TEXT NOT NULL,
                    company TEXT,
                    text TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'note'
                        CHECK (kind IN ('note','call','deal')),
                    phone TEXT,
                    email TEXT,
                    source TEXT NOT NULL DEFAULT 'manual'
                        CHECK (source IN ('voice','chat','manual')),
                    created_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_clients_created ON client_notes(created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_events_start ON events(start_at);
                CREATE INDEX IF NOT EXISTS idx_money_date ON money_records(occurred_on DESC);
                CREATE INDEX IF NOT EXISTS idx_memory_updated ON memory_notes(updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_memory_supersedes ON memory_notes(supersedes_id);
                CREATE INDEX IF NOT EXISTS idx_reminders_fire ON reminders(active, fire_at);
                CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status, updated_at DESC);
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

    # --- memory notes (S10/F05) ---------------------------------------------
    # Notes are never edited in place: a correction is a NEW note whose
    # supersedes_id points at the old one, so the change history ("как
    # менялось", F05) stays intact. A note is "current" while no other
    # note supersedes it.
    def add_memory(self, text: str, kind: str = "fact", source: str = "manual",
                   supersedes_id: str | None = None) -> dict:
        note = {
            "id": str(uuid.uuid4()),
            "text": text,
            "kind": kind,
            "source": source,
            "supersedes_id": supersedes_id,
        }
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO memory_notes(id, text, kind, source, "
                "supersedes_id, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (note["id"], text, kind, source, supersedes_id, now, now),
            )
        return dict(note, created_at=now, updated_at=now)

    def list_memory(self, kind: str | None = None, search: str = "",
                    include_superseded: bool = False, limit: int = 200) -> list[dict]:
        clause = ""
        params: list = []
        if kind in ("fact", "preference", "context"):
            clause += " AND kind = ?"
            params.append(kind)
        if not include_superseded:
            clause += (" AND NOT EXISTS (SELECT 1 FROM memory_notes n2 "
                       "WHERE n2.supersedes_id = memory_notes.id)")
        params.append(limit)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, kind, source, supersedes_id, "
                "created_at, updated_at FROM memory_notes "
                "WHERE 1=1" + clause + " "
                "ORDER BY updated_at DESC, created_at DESC LIMIT ?",
                params,
            ).fetchall()
        notes = [dict(r) for r in rows]
        needle = (search or "").strip().casefold()
        if needle:
            notes = [n for n in notes if needle in (n["text"] or "").casefold()]
        return notes

    def memory_chain(self, note_id: str) -> list[dict]:
        """Full supersede chain ending at note_id, oldest first."""
        with self._lock, self._connect() as conn:
            by_id = {r["id"]: dict(r) for r in conn.execute(
                "SELECT id, text, kind, source, supersedes_id, "
                "created_at, updated_at FROM memory_notes").fetchall()}
        chain: list[dict] = []
        seen: set[str] = set()
        cur = by_id.get(note_id)
        while cur and cur["id"] not in seen:
            seen.add(cur["id"])
            chain.append(cur)
            cur = by_id.get(cur["supersedes_id"] or "")
        return list(reversed(chain))

    def delete_memory(self, note_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM memory_notes WHERE id = ?",
                               (note_id,))
            return cur.rowcount > 0

    def memory_counts(self) -> dict:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT kind, COUNT(*) AS n FROM memory_notes GROUP BY kind"
            ).fetchall()
            total = conn.execute(
                "SELECT COUNT(*) AS n FROM memory_notes").fetchone()["n"]
            current = conn.execute(
                "SELECT COUNT(*) AS n FROM memory_notes "
                "WHERE NOT EXISTS (SELECT 1 FROM memory_notes n2 "
                "WHERE n2.supersedes_id = memory_notes.id)").fetchone()["n"]
        counts = {"total": int(total or 0), "current": int(current or 0)}
        for r in rows:
            counts[r["kind"]] = int(r["n"] or 0)
        return counts

    def active_memory_context(self, limit: int = 40) -> list[dict]:
        """Current notes for the brain system context, newest first."""
        return self.list_memory(limit=limit)

    # --- client notes (CRM-lite, «Руки» релиза 1) --------------------------
    def add_client_note(self, client: str, text: str, kind: str = "note",
                        company: str | None = None, phone: str | None = None,
                        email: str | None = None,
                        source: str = "manual") -> dict:
        row = {
            "id": str(uuid.uuid4()),
            "client": client,
            "company": company,
            "text": text,
            "kind": kind if kind in ("note", "call", "deal") else "note",
            "phone": phone,
            "email": email,
            "source": source,
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO client_notes(id, client, company, text, kind, "
                "phone, email, source, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (row["id"], client, company, text, row["kind"], phone, email,
                 source, time.time()),
            )
        return dict(row, created_at=time.time())

    def list_client_notes(self, limit: int = 100, search: str = "") -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, client, company, text, kind, phone, email, source, "
                "created_at FROM client_notes ORDER BY created_at DESC LIMIT ?",
                (limit,)).fetchall()
        notes = [dict(r) for r in rows]
        needle = (search or "").strip().casefold()
        if needle:
            notes = [n for n in notes
                     if needle in (n["client"] or "").casefold()
                     or needle in (n["company"] or "").casefold()
                     or needle in (n["text"] or "").casefold()]
        return notes

    # --- reminders (S09/F03) -----------------------------------------------
    # A reminder is "active" while it still has an upcoming occurrence.
    # One-shot reminders become inactive when they fire; daily/weekly ones
    # keep firing and are moved to the next occurrence (fired_at keeps the
    # time of the last firing for the "сработало" history).
    def add_reminder(self, text: str, kind: str = "reminder", fire_at: float = 0.0,
                     repeat: str = "none", source: str = "manual") -> dict:
        now = time.time()
        row = {
            "id": str(uuid.uuid4()),
            "text": text,
            "kind": kind,
            "fire_at": float(fire_at),
            "repeat": repeat,
            "source": source,
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO reminders(id, text, kind, fire_at, repeat, source, "
                "created_at, fired_at, active) VALUES (?, ?, ?, ?, ?, ?, ?, NULL, 1)",
                (row["id"], text, kind, row["fire_at"], repeat, source, now),
            )
        return dict(row, created_at=now, fired_at=None, active=1)

    def list_reminders(self) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, kind, fire_at, repeat, source, created_at, "
                "fired_at, active FROM reminders ORDER BY fire_at ASC").fetchall()
        return [dict(r) for r in rows]

    def due_reminders(self, now: float) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, text, kind, fire_at, repeat, source, created_at, "
                "fired_at, active FROM reminders "
                "WHERE active = 1 AND fire_at <= ? ORDER BY fire_at ASC",
                (now,)).fetchall()
        return [dict(r) for r in rows]

    def fire_reminder(self, reminder_id: str, when: float,
                      next_fire_at: float | None = None) -> bool:
        """Mark a reminder as fired. next_fire_at keeps repeating ones alive."""
        with self._lock, self._connect() as conn:
            if next_fire_at is None:
                cur = conn.execute(
                    "UPDATE reminders SET fired_at = ?, active = 0 WHERE id = ?",
                    (when, reminder_id))
            else:
                cur = conn.execute(
                    "UPDATE reminders SET fired_at = ?, fire_at = ? WHERE id = ?",
                    (when, next_fire_at, reminder_id))
            return cur.rowcount > 0

    def delete_reminder(self, reminder_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
            return cur.rowcount > 0

    # --- tasks (F08) -------------------------------------------------------
    def add_task(self, goal: str, settings: dict | None = None, project_path: str | None = None,
                 source: str = "manual") -> dict:
        now = time.time()
        task = {
            "id": str(uuid.uuid4()),
            "goal": goal,
            "status": "pending",
            "plan_json": "[]",
            "current_step": 0,
            "journal_json": "[]",
            "results_json": "[]",
            "settings_json": json.dumps(settings or {}, ensure_ascii=False),
            "project_path": project_path,
            "source": source,
        }
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO tasks(id, goal, status, plan_json, current_step, journal_json, "
                "results_json, settings_json, project_path, source, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (task["id"], goal, "pending", "[]", 0, "[]", "[]",
                 task["settings_json"], project_path, source, now, now),
            )
        return dict(task, created_at=now, updated_at=now)

    def get_task(self, task_id: str) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, goal, status, plan_json, current_step, journal_json, "
                "results_json, settings_json, project_path, source, created_at, updated_at "
                "FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        t = dict(row)
        t["plan"] = json.loads(t.pop("plan_json") or "[]")
        t["journal"] = json.loads(t.pop("journal_json") or "[]")
        t["results"] = json.loads(t.pop("results_json") or "[]")
        t["settings"] = json.loads(t.pop("settings_json") or "{}")
        return t

    def list_tasks(self, status: str | None = None) -> list[dict]:
        clause = ""
        params: list = []
        if status:
            clause = " WHERE status = ?"
            params.append(status)
        params.append(100)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, goal, status, plan_json, current_step, journal_json, "
                "results_json, settings_json, project_path, source, created_at, updated_at "
                "FROM tasks" + clause + " ORDER BY updated_at DESC LIMIT ?", params).fetchall()
        tasks = []
        for r in rows:
            t = dict(r)
            t["plan"] = json.loads(t.pop("plan_json") or "[]")
            t["journal"] = json.loads(t.pop("journal_json") or "[]")
            t["results"] = json.loads(t.pop("results_json") or "[]")
            t["settings"] = json.loads(t.pop("settings_json") or "{}")
            tasks.append(t)
        return tasks

    def update_task(self, task_id: str, **fields) -> bool:
        allowed = {"goal", "status", "plan", "current_step", "journal", "results", "settings", "project_path"}
        updates = []
        params = []
        for k, v in fields.items():
            if k not in allowed:
                continue
            if k in ("plan", "journal", "results", "settings"):
                updates.append(f"{k}_json = ?")
                params.append(json.dumps(v, ensure_ascii=False))
            else:
                updates.append(f"{k} = ?")
                params.append(v)
        if not updates:
            return False
        updates.append("updated_at = ?")
        params.append(time.time())
        params.append(task_id)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)
            return cur.rowcount > 0

    def delete_task(self, task_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            return cur.rowcount > 0

    def task_counts(self) -> dict:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) AS n FROM tasks GROUP BY status").fetchall()
            total = conn.execute("SELECT COUNT(*) AS n FROM tasks").fetchone()["n"]
        counts = {"total": int(total or 0)}
        for r in rows:
            counts[r["status"]] = int(r["n"] or 0)
        return counts
