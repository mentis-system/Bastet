"""Bastet core server: serves the Studio/widget UI and the /core/stream
WebSocket (conversation states + brain replies), per architecture.md.

Vertical slice (F01+F02):
- GET  /            -> UI (app/ui/index.html)
- WS   /core/stream -> JSON events: {type: user|state|reply|error|providers, ...}
- POST /api/brain/select   {provider, config}  -> choose brain source
- POST /api/brain/probe    {}                  -> statuses of all providers
- POST /api/chat/clear     {}                  -> clear history
- WS (S10/F05)           -> memory/memory-add/memory-delete/memory-soul

Run:  python -m core.server   (from app/ directory, venv activated)
"""

from __future__ import annotations

import asyncio
import json
import mimetypes
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from websockets.asyncio.server import serve
from websockets.http11 import Response
from websockets.datastructures import Headers  # noqa: F401  (re-exported for tests)

from core.brains import BYOK_PRESETS, ByokBrain, EchoBrain, LocalBrain, SubscriptionBrain
from core.state import State
from core.voice import build_voice_providers

APP_DIR = Path(__file__).resolve().parent.parent
UI_DIR = APP_DIR / "ui"
STATE_DIR = APP_DIR / "state"
DESIGN_DIR = APP_DIR.parent / "replica" / "design"
HOST, PORT = "127.0.0.1", 8765

# Multi-currency money (F04): amounts are stored per record in minor units
# of their own currency; different currencies are never summed together.
SUPPORTED_CURRENCIES = (
    "USD", "EUR", "GBP", "CHF", "PLN", "CZK", "HUF", "SEK", "NOK", "DKK",
    "AED", "TRY", "UAH", "KZT", "RUB",
)

# Memory (S10/F05): kinds mirror schema.sql memory_notes. Soul and
# constitution are free-text settings the owner edits on the screen;
# both ride along in the brain system context.
MEMORY_KINDS = ("fact", "preference", "context")
MEMORY_KIND_LABELS = {"fact": "Факт", "preference": "Предпочтение",
                      "context": "Контекст"}
MEMORY_SOURCE_LABELS = {"voice": "голосом", "chat": "из чата",
                        "manual": "вручную"}
SOUL_SETTING, CONSTITUTION_SETTING = "soul_text", "constitution_text"
MEMORY_TEXT_MAX = 1000


class Core:
    def __init__(self) -> None:
        self.state = State(STATE_DIR)
        self.clients: set = set()
        self.brains = self._build_brains()
        self.active_id = self.state.get_setting("active_brain", "echo") or "echo"
        self._build_voice()
        # S05: unconfirmed calendar events (voice/manual risky actions queue
        # here until the owner says yes; see F04 in recon).
        self.pending_events: dict[str, dict] = {}

    def _build_voice(self) -> None:
        cfg = self.state.get_json_setting("voice_config", {})
        cfg["_active_ears"] = self.state.get_setting("active_ears", "browser") or "browser"
        cfg["_active_voice"] = self.state.get_setting("active_voice", "browser") or "browser"
        (self.ears, self.voices,
         self.active_ears_id, self.active_voice_id) = build_voice_providers(cfg)

    def _build_brains(self) -> dict:
        cfg = self.state.get_json_setting("brain_config", {})
        return {
            "echo": EchoBrain(),
            "subscription": SubscriptionBrain(
                base_url=cfg.get("subscription_url", ""),
                api_key=cfg.get("subscription_key", "")),
            "byok": ByokBrain(
                base_url=cfg.get("byok_url", ""),
                api_key=cfg.get("byok_key", ""),
                model=cfg.get("byok_model", ""),
                preset=cfg.get("byok_preset", "custom")),
            "local": LocalBrain(base_url=cfg.get("local_url", "http://127.0.0.1:11434")),
        }

    def provider_statuses(self) -> list[dict]:
        out = []
        for pid, brain in self.brains.items():
            st = brain.status()
            out.append({
                "id": st.id, "kind": st.kind, "state": st.state,
                "detail": st.detail, "models": st.models,
                "active": pid == self.active_id,
                "preset": st.preset, "preset_label": st.preset_label,
                "key_set": st.key_set,
                "url": getattr(brain, "base_url", ""),
            })
        return out

    def voice_statuses(self) -> dict:
        def pack(providers: dict, active_id: str) -> list[dict]:
            out = []
            for pid, prov in providers.items():
                st = prov.status()
                out.append({
                    "id": st.id, "kind": st.kind, "state": st.state,
                    "detail": st.detail, "models": st.models,
                    "active": pid == active_id,
                })
            return out

        return {
            "ears": pack(self.ears, self.active_ears_id),
            "voices": pack(self.voices, self.active_voice_id),
            "active_ears": self.active_ears_id,
            "active_voice": self.active_voice_id,
        }

    def select_voice(self, kind: str, provider_id: str, config: dict) -> dict:
        """kind: 'ears' | 'voice'. Returns {'ok': bool, ...}."""
        pool = self.ears if kind == "ears" else self.voices
        if kind not in ("ears", "voice") or provider_id not in pool:
            return {"ok": False, "error": f"Неизвестный голосовой источник: {kind}/{provider_id}"}
        cfg = self.state.get_json_setting("voice_config", {})
        for k, v in (config or {}).items():
            if v:
                cfg[k] = v
        self.state.set_json_setting("voice_config", cfg)
        self.state.set_setting("active_" + ("ears" if kind == "ears" else "voice"), provider_id)
        self._build_voice()
        return {"ok": True, "voice": self.voice_statuses()}

    def select_brain(self, provider_id: str, config: dict) -> dict:
        if provider_id not in self.brains:
            return {"ok": False, "error": f"Неизвестный источник мозга: {provider_id}"}
        cfg = self.state.get_json_setting("brain_config", {})
        config = dict(config or {})
        if provider_id == "byok":
            preset_id = config.get("byok_preset", "")
            preset = BYOK_PRESETS.get(preset_id) if preset_id else None
            if preset is not None:
                cfg["byok_preset"] = preset_id
                if not config.get("byok_url"):
                    cfg["byok_url"] = preset["base_url"]
                if not config.get("byok_model") and preset["model"]:
                    cfg["byok_model"] = preset["model"]
        for k, v in config.items():
            if v:
                cfg[k] = v
        self.state.set_json_setting("brain_config", cfg)
        self.brains = self._build_brains()
        self.active_id = provider_id
        self.state.set_setting("active_brain", provider_id)
        return {"ok": True, "providers": self.provider_statuses()}

    # --- S05 calendar + money ----------------------------------------------
    @staticmethod
    def _month_bounds(year: int, month: int) -> tuple[datetime, datetime, date, date]:
        first = datetime(year, month, 1)
        nxt = datetime(year + (month == 12), 1 if month == 12 else month + 1, 1)
        return first, nxt, first.date(), (nxt - timedelta(days=1)).date()

    @staticmethod
    def _parse_dt(value) -> float | None:
        """Accept ISO datetime, epoch seconds, or None; return epoch (local)."""
        if value is None or value == "":
            return None
        if isinstance(value, (int, float)):
            return float(value)
        s = str(value).strip()
        try:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None

    @staticmethod
    def _parse_day(value, fallback: date) -> date:
        if isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            try:
                return date.fromisoformat(value)
            except ValueError:
                pass
        return fallback

    def planner_snapshot(self, year: int | None = None, month: int | None = None,
                         period: str = "month", currency: str | None = None) -> dict:
        today = date.today()
        year = year or today.year
        month = month or today.month
        if not (1 <= month <= 12):
            month = today.month
        if period == "day":
            d0 = d1 = today
            start_dt = datetime(today.year, today.month, today.day)
            end_dt = start_dt + timedelta(days=1)
        elif period == "week":
            d0 = today - timedelta(days=today.weekday())
            d1 = d0 + timedelta(days=6)
            start_dt = datetime(d0.year, d0.month, d0.day)
            end_dt = start_dt + timedelta(days=7)
        elif period == "year":
            d0, d1 = date(year, 1, 1), date(year, 12, 31)
            start_dt = datetime(year, 1, 1)
            end_dt = datetime(year + 1, 1, 1)
        else:  # month (default)
            start_dt, end_dt, d0, d1 = self._month_bounds(year, month)
        events = self.state.list_events(start_dt.timestamp(), end_dt.timestamp())
        # month grid always shows the calendar month of the requested year/month
        m_start, m_end, _md0, _md1 = self._month_bounds(year, month)
        month_events = self.state.list_events(m_start.timestamp(), m_end.timestamp())
        selected_currency = str(currency or "").strip().upper()
        if selected_currency in ("", "ALL") or selected_currency not in SUPPORTED_CURRENCIES:
            selected_currency = None
        records = self.state.list_money(d0.isoformat(), d1.isoformat(),
                                        currency=selected_currency)
        totals = self.state.money_totals(d0.isoformat(), d1.isoformat(),
                                         currency=selected_currency)
        return {
            "month": {"year": year, "month": month, "events": month_events},
            "period": period,
            "period_range": {"from": d0.isoformat(), "to": d1.isoformat()},
            "currency": selected_currency or "ALL",
            "currencies": self.state.list_currencies(d0.isoformat(), d1.isoformat()),
            "events": events,
            "money": {"records": records, "totals": totals},
            "pending": list(self.pending_events.values()),
            "today": today.isoformat(),
        }

    def add_event_request(self, data: dict) -> dict:
        """Validate an event; queue it instead of saving when it overlaps
        (or when explicitly unconfirmed). Returns {ok, pending|event, ...}."""
        title = str(data.get("title", "")).strip()
        if not title:
            return {"ok": False, "error": "Не указано название события"}
        start = self._parse_dt(data.get("start_at") or data.get("start"))
        if start is None:
            return {"ok": False, "error": "Не указана дата и время начала"}
        end = self._parse_dt(data.get("end_at") or data.get("end"))
        date_only = data.get("date_only") or None
        if date_only:
            date_only = self._parse_day(str(date_only), date.today()).isoformat()
        if end is not None and end <= start and not date_only:
            return {"ok": False, "error": "Конец события не позже начала"}
        try:
            reminder_min = int(data.get("reminder_min", 15))
        except (TypeError, ValueError):
            reminder_min = 15
        reminder_min = max(0, min(reminder_min, 7 * 24 * 60))
        source = data.get("source") if data.get("source") in ("manual", "voice") else "manual"
        ev = {"title": title, "start_at": start, "end_at": end,
              "date_only": date_only, "reminder_min": reminder_min, "source": source}
        conflicts = (self.state.overlapping_events(start, end)
                     if end is not None and not date_only else [])
        needs_confirm = bool(data.get("needs_confirm")) or bool(conflicts)
        if needs_confirm:
            pid = f"p{int(time.time() * 1000)}"
            pending = dict(ev, id=pid, conflicts=conflicts)
            self.pending_events[pid] = pending
            return {"ok": True, "pending": pending, "conflicts": conflicts}
        saved = self.state.add_event(**ev)
        return {"ok": True, "event": saved}

    def confirm_event(self, pending_id: str) -> dict:
        pending = self.pending_events.pop(pending_id, None)
        if pending is None:
            return {"ok": False, "error": "Заявка не найдена (уже подтверждена или отменена)"}
        ev = {k: pending[k] for k in
              ("title", "start_at", "end_at", "date_only", "reminder_min", "source")}
        saved = self.state.add_event(**ev)
        return {"ok": True, "event": saved}

    def cancel_pending_event(self, pending_id: str) -> bool:
        return self.pending_events.pop(pending_id, None) is not None

    MONEY_CATEGORIES = (
        "food", "transport", "housing", "health", "entertainment",
        "shopping", "income_other", "other",
    )

    def add_money_request(self, data: dict) -> dict:
        kind = data.get("kind")

        if kind not in ("income", "expense", "plan"):
            return {"ok": False, "error": "Вид записи — доход, расход или план"}
        text = str(data.get("amount", "")).replace("\u00a0", " ").replace("\u202f", " ").strip()
        text = text.replace(" ", "")
        if "," in text and "." in text:
            # European format: 1.234,56 (dot = thousands, comma = decimal)
            text = text.replace(".", "").replace(",", ".")
        elif "," in text:
            text = text.replace(",", ".")
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*", text or "")
        if not m:
            raw_minor = data.get("amount_minor")
            if not isinstance(raw_minor, (int, float)) or float(raw_minor) <= 0:
                return {"ok": False, "error": "Укажите сумму, например 250 или 250.50"}
            amount_minor = int(raw_minor)
        else:
            amount_minor = int(round(float(m.group(1)) * 100))

        if amount_minor <= 0:
            return {"ok": False, "error": "Сумма должна быть больше нуля"}
        category = str(data.get("category") or "other").strip().lower()
        if category not in self.MONEY_CATEGORIES:
            category = "other"
        currency = str(data.get("currency") or "USD").strip().upper()
        if currency not in SUPPORTED_CURRENCIES:
            return {"ok": False,
                    "error": "Валюта — выберите доллар, евро или другую из списка"}
        occurred = self._parse_day(str(data.get("occurred_on") or ""), date.today())
        note = str(data.get("note") or "").strip() or None
        if note and len(note) > 200:
            note = note[:200]
        rec = self.state.add_money(kind, amount_minor, currency, category,
                                   note, occurred.isoformat())
        return {"ok": True, "record": rec}

    # --- S10 memory & soul (F05) ---------------------------------------------
    def _memory_snapshot(self, kind: str | None = None, search: str = "") -> dict:
        # Include superseded notes so client can render the supersede chain/history
        notes = self.state.list_memory(kind=kind, search=search, include_superseded=True)
        return {
            "notes": notes,
            "counts": self.state.memory_counts(),
            "soul": self.state.get_setting(SOUL_SETTING, ""),
            "constitution": self.state.get_setting(CONSTITUTION_SETTING, ""),
        }

    def add_memory_request(self, data: dict, default_source: str = "manual") -> dict:
        text = str(data.get("text", "")).strip()
        if not text:
            return {"ok": False, "error": "Пустая запись — напишите, что запомнить"}
        if len(text) > MEMORY_TEXT_MAX:
            return {"ok": False,
                    "error": f"Запись длиннее {MEMORY_TEXT_MAX} символов"}
        kind = str(data.get("kind") or "fact").strip().lower()
        if kind not in MEMORY_KINDS:
            kind = "fact"
        source = data.get("source") if data.get("source") in (
            "voice", "chat", "manual") else default_source
        supersedes_id = data.get("supersedes_id") or None
        note = self.state.add_memory(text, kind, source, supersedes_id)
        snap = self._memory_snapshot()
        return {"ok": True, "note": note, **snap}

    def delete_memory_request(self, note_id: str) -> dict:
        if not self.state.delete_memory(note_id or ""):
            return {"ok": False, "error": "Запись памяти не найдена"}
        return {"ok": True, **self._memory_snapshot()}

    def clear_memory_request(self) -> dict:
        """Test-only: clear all memory notes and soul/constitution."""
        with self.state._lock, self.state._connect() as conn:
            conn.execute("DELETE FROM memory_notes")
            conn.execute(
                "DELETE FROM settings WHERE key IN (?, ?)",
                (SOUL_SETTING, CONSTITUTION_SETTING),
            )
        return {"ok": True, **self._memory_snapshot()}

    # --- test support ---------------------------------------------------------
    def clear_all_test_data(self) -> dict:
        """Test-only: clear all user data (memory, chat, events, money, settings)."""
        with self.state._lock, self.state._connect() as conn:
            conn.execute("DELETE FROM memory_notes")
            conn.execute("DELETE FROM chat_messages")
            conn.execute("DELETE FROM events")
            conn.execute("DELETE FROM money_records")
            conn.execute(
                "DELETE FROM settings WHERE key IN (?, ?)",
                (SOUL_SETTING, CONSTITUTION_SETTING),
            )
        return {"ok": True, **self._memory_snapshot()}

    def set_soul_request(self, data: dict) -> dict:
        soul = str(data.get("soul", "")).strip()
        constitution = str(data.get("constitution", "")).strip()
        if len(soul) > 4000 or len(constitution) > 4000:
            return {"ok": False, "error": "Текст длиннее 4000 символов"}
        self.state.set_setting(SOUL_SETTING, soul)
        self.state.set_setting(CONSTITUTION_SETTING, constitution)
        return {"ok": True, **self._memory_snapshot()}

    def memory_context_text(self) -> str:
        """System-context block for the brain: constitution, soul, notes."""
        parts: list[str] = []
        constitution = self.state.get_setting(CONSTITUTION_SETTING, "").strip()
        if constitution:
            parts.append("Конституция (правила, которыми ты живёшь):\n" + constitution)
        soul = self.state.get_setting(SOUL_SETTING, "").strip()
        if soul:
            parts.append("Душа (твой характер и тон):\n" + soul)
        notes = self.state.active_memory_context(limit=40)
        if notes:
            lines = "\n".join(
                "- " + (MEMORY_KIND_LABELS.get(n["kind"], n["kind"]) + ": ")
                + (n["text"] or "") for n in notes)
            parts.append("Что ты помнишь о владельце (актуальное):\n" + lines)
        return "\n\n".join(parts).strip()

    @staticmethod
    def _memory_intent(text: str) -> tuple[str, str] | None:
        """Chat commands (F05): ('remember', text) | ('history', query)."""
        low = text.strip().lower()
        for prefix in ("запомни:", "запомни,", "запомни "):
            if low.startswith(prefix):
                return "remember", text.strip()[len(prefix):].strip()
        if low.startswith(("что помнишь", "что ты помнишь", "как менялось",
                           "покажи память", "покажи, что помнишь")):
            query = low
            for marker in ("про ", "о ", "об "):
                idx = query.rfind(marker)
                if idx > 0:
                    tail = query[idx + len(marker):].strip().rstrip("?.! ")
                    if tail and len(tail) <= 80:
                        return "history", tail
                    break
            return "history", ""
        return None

    def recent_memory_text(self, query: str = "", limit: int = 8) -> str:
        notes = self.state.list_memory(search=query, limit=limit)
        if not notes:
            return "Я пока ничего не помню" + (f" про «{query}»." if query else ".")
        lines = []
        for n in notes:
            when = datetime.fromtimestamp(
                n["updated_at"]).strftime("%d.%m.%Y")
            lines.append(f"- {when}: {n['text']}")
        head = (f"Помню про «{query}»: " if query else "Помню сейчас:\n")
        return head + "\n".join(lines)

    def memory_history_text(self, query: str = "", limit: int = 6) -> str:
        notes = self.state.list_memory(search=query, limit=limit)
        if not notes:
            return ("Ничего про это не помню — спросите «запомни …», "
                    "и я запишу.")
        blocks = []
        for n in notes:
            chain = self.state.memory_chain(n["id"])
            if len(chain) <= 1:
                blocks.append(f"«{n['text']}» — изменений не было.")
            else:
                steps = " → ".join(
                    "«" + c["text"] + "» (" + datetime.fromtimestamp(
                        c["created_at"]).strftime("%d.%m.%Y") + ")"
                    for c in chain)
                blocks.append("Как менялось: " + steps)
        return "\n".join(blocks)

    async def broadcast(self, payload: dict) -> None:
        if not self.clients:
            return
        msg = json.dumps(payload, ensure_ascii=False)
        dead = set()

        async def send_one(client) -> None:
            try:
                # A half-open client (closed tab, crashed probe) must not
                # starve everyone else: bound each send in time.
                await asyncio.wait_for(client.send(msg), timeout=5)
            except Exception:
                dead.add(client)

        # Send to every client concurrently: one stalled socket must not
        # delay the live ones by its timeout (that showed up as flaky
        # UI state in e2e runs).
        await asyncio.gather(*(send_one(c) for c in list(self.clients)))
        self.clients -= dead

    async def handle_user_text(self, text: str, source: str = "text") -> None:
        text = (text or "").strip()
        msg = self.state.add_message("user", text, None)
        await self.broadcast({"type": "user", "message": msg, "source": source})
        intent = self._memory_intent(text)
        if intent is not None:
            kind, payload = intent
            if kind == "remember":
                src = "voice" if source == "voice" else "chat"
                res = self.add_memory_request({"text": payload}, default_source=src)
                answer = ("Запомнила: " + payload if res.get("ok")
                          else res.get("error", "Не смогла запомнить"))
            else:
                answer = self.memory_history_text(payload)
            saved = self.state.add_message("assistant", answer,
                                           self.active_id)
            await self.broadcast({"type": "state", "state": "speaking"})
            await self.broadcast({"type": "reply", "message": saved,
                                  "model": None,
                                  "provider": self.active_id,
                                  "voice": self.active_voice_id,
                                  "speak": self.active_voice_id != "none"})
            await self.broadcast({"type": "state", "state": "idle"})
            return
        await self.broadcast({"type": "state", "state": "thinking"})
        brain = self.brains.get(self.active_id, self.brains["echo"])
        history = [{"role": m["role"], "content": m["text"]}
                   for m in self.state.history(10) if m["id"] != msg["id"]
                   and m["role"] in ("user", "assistant")]
        ctx = self.memory_context_text()
        if ctx:
            history = [{"role": "system", "content": ctx}] + history
        reply = await asyncio.to_thread(brain.reply, text, history)
        if reply.error:
            await self.broadcast({"type": "error", "text": reply.error, "provider": reply.provider})
            await self.broadcast({"type": "state", "state": "idle"})
            return
        saved = self.state.add_message("assistant", reply.text, reply.provider)
        await self.broadcast({"type": "state", "state": "speaking"})
        await self.broadcast({"type": "reply", "message": saved,
                              "model": reply.model, "provider": reply.provider,
                              "voice": self.active_voice_id,
                              "speak": self.active_voice_id != "none"})
        await self.broadcast({"type": "state", "state": "idle"})

    async def handle_ws(self, ws) -> None:
        self.clients.add(ws)
        try:
            await ws.send(json.dumps({
                "type": "hello",
                "history": self.state.history(50),
                "providers": self.provider_statuses(),
                "brain_presets": BYOK_PRESETS,
                "voice": self.voice_statuses(),
                "planner": self.planner_snapshot(),
                "memory": self._memory_snapshot(),
                "active_brain": self.active_id,
                "state": "idle",
            }, ensure_ascii=False))
            async for raw in ws:
                try:
                    data = json.loads(raw)
                except ValueError:
                    continue
                kind = data.get("type")
                if kind == "heard":
                    asyncio.create_task(self.handle_user_text(
                        data.get("text", ""), source="voice"))
                elif kind == "say":
                    asyncio.create_task(self.handle_user_text(data.get("text", "")))
                elif kind == "interrupted":
                    await self.broadcast({"type": "interrupted"})
                elif kind == "voice-select":
                    res = self.select_voice(data.get("kind", "voice"),
                                            data.get("provider", ""),
                                            data.get("config") or {})
                    await ws.send(json.dumps({"type": "voice",
                                               "voice": res.get("voice", self.voice_statuses()),
                                               "error": res.get("error")}, ensure_ascii=False))
                elif kind == "probe-voice":
                    await ws.send(json.dumps({"type": "voice",
                                               "voice": self.voice_statuses()}, ensure_ascii=False))
                elif kind == "probe-byok":
                    # Real GET /models against the operator with the typed key;
                    # nothing is saved here. Offloaded: sync HTTP in loop deadlocks.
                    cfg_in = data.get("config") or {}
                    preset_id = cfg_in.get("byok_preset", "") or ""
                    preset = BYOK_PRESETS.get(preset_id, {})
                    saved = self.state.get_json_setting("brain_config", {})
                    probe = ByokBrain(
                        base_url=cfg_in.get("byok_url") or preset.get("base_url", "") or saved.get("byok_url", ""),
                        api_key=cfg_in.get("byok_key") or saved.get("byok_key", ""),
                        model=cfg_in.get("byok_model") or preset.get("model", "") or saved.get("byok_model", ""),
                        preset=preset_id or "custom")
                    res = await asyncio.to_thread(probe.check)
                    await ws.send(json.dumps({"type": "byok-probe", **res},
                                             ensure_ascii=False))
                elif kind == "probe":
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": self.provider_statuses()},
                                              ensure_ascii=False))
                elif kind == "select":
                    res = self.select_brain(data.get("provider", ""), data.get("config") or {})
                    await ws.send(json.dumps({"type": "providers",
                                               "providers": res.get("providers", []),
                                               "active_brain": self.active_id,
                                               "error": res.get("error")}, ensure_ascii=False))
                elif kind == "clear":
                    self.state.clear_history()
                    await ws.send(json.dumps({"type": "cleared"}, ensure_ascii=False))
                elif kind == "planner":
                    snap = await asyncio.to_thread(
                        self.planner_snapshot,
                        data.get("year"), data.get("month"),
                        data.get("period", "month"), data.get("currency"))
                    await ws.send(json.dumps({"type": "planner", **snap},
                                             ensure_ascii=False))
                elif kind == "event-add":
                    res = await asyncio.to_thread(self.add_event_request,
                                                  data.get("event") or {})
                    if res.get("pending"):
                        await self.broadcast({"type": "planner-pending",
                                              "pending": res["pending"]})
                        await ws.send(json.dumps({"type": "event-ok", **res},
                                                 ensure_ascii=False))
                    elif res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка события")},
                                                 ensure_ascii=False))
                elif kind == "event-confirm":
                    res = await asyncio.to_thread(self.confirm_event,
                                                  data.get("id", ""))
                    if res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка подтверждения")},
                                                 ensure_ascii=False))
                elif kind == "event-cancel":
                    ok = self.cancel_pending_event(data.get("id", ""))
                    snap = await asyncio.to_thread(self.planner_snapshot)
                    await self.broadcast({"type": "planner", **snap})
                    if not ok:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Заявка не найдена"}, ensure_ascii=False))
                elif kind == "event-delete":
                    removed = await asyncio.to_thread(self.state.delete_event,
                                                      data.get("id", ""))
                    if removed:
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Событие не найдено"}, ensure_ascii=False))
                elif kind == "money-add":
                    res = await asyncio.to_thread(self.add_money_request,
                                                  data.get("record") or {})
                    if res.get("ok"):
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка записи денег")},
                                                 ensure_ascii=False))
                elif kind == "money-delete":
                    removed = await asyncio.to_thread(self.state.delete_money,
                                                      data.get("id", ""))
                    if removed:
                        snap = await asyncio.to_thread(self.planner_snapshot)
                        await self.broadcast({"type": "planner", **snap})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": "Запись не найдена"}, ensure_ascii=False))
                elif kind == "memory":
                    snap = await asyncio.to_thread(
                        self._memory_snapshot,
                        data.get("kind"),
                        str(data.get("search") or ""))
                    await ws.send(json.dumps({"type": "memory", **snap},
                                             ensure_ascii=False))
                elif kind == "memory-add":
                    res = await asyncio.to_thread(
                        self.add_memory_request, data.get("note") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка памяти")},
                                                 ensure_ascii=False))
                elif kind == "memory-delete":
                    res = await asyncio.to_thread(
                        self.delete_memory_request, data.get("id", ""))
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Запись не найдена")},
                                                 ensure_ascii=False))
                elif kind == "memory-soul":
                    res = await asyncio.to_thread(
                        self.set_soul_request, data.get("soul") or {})
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка души")},
                                                 ensure_ascii=False))
                elif kind == "memory-clear":
                    res = await asyncio.to_thread(self.clear_memory_request)
                    if res.get("ok"):
                        await self.broadcast({"type": "memory", **res})
                    else:
                        await ws.send(json.dumps({"type": "error",
                                                  "text": res.get("error", "Ошибка очистки")},
                                                 ensure_ascii=False))
        except Exception:
            pass
        finally:
            self.clients.discard(ws)


def _static_response(core: Core, path: str) -> Response:
    """Serve UI files: app/ui + design tokens from replica/design."""
    rel = path.lstrip("/")
    if rel in ("", "index.html"):
        rel = "index.html"
    candidates = []
    if rel.startswith("design/"):
        candidates.append(DESIGN_DIR / rel[len("design/"):])
    candidates.append(UI_DIR / rel)
    p = next((c for c in candidates if c.is_file()), None)
    if p is None:
        return Response(404, "Not Found", Headers([("Content-Type", "text/plain; charset=utf-8")]),
                        ("Файл не найден: " + path).encode("utf-8"))
    body = p.read_bytes()
    ctype = mimetypes.guess_type(p.name)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
        ctype += "; charset=utf-8"
    return Response(200, "OK", Headers([("Content-Type", ctype)]), body)


def _parse_query(path: str) -> tuple[str, str]:
    if "?" in path:
        base, qs = path.split("?", 1)
        return base, qs
    return path, ""


async def http_handler(core: Core, request) -> Response:
    path, _qs = _parse_query(request.path)
    if path.startswith("/ws") or path == "/core/stream":
        return None  # let websockets upgrade
    if path == "/api/test/clear" and request.method == "POST":
        res = core.clear_all_test_data()
        if res.get("ok"):
            await core.broadcast({"type": "memory", **res})
        body = json.dumps(res, ensure_ascii=False).encode("utf-8")
        return Response(200, "OK", Headers([("Content-Type", "application/json; charset=utf-8")]), body)
    return _static_response(core, path)


async def main() -> None:
    core = Core()

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await http_handler(core, request)

    async with serve(handler, HOST, PORT, process_request=http_conn) as server:
        print(f"Bastet core: http://{HOST}:{PORT}/  ws://{HOST}:{PORT}/core/stream")
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())

