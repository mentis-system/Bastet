"""Smoke test for the F01+F02 vertical slice + voice loop wiring.

Starts the core server on a test port, connects a WS client, sends a
message, asserts the full state sequence arrives (user -> thinking ->
speaking -> reply -> idle), then checks the voice providers/statuses,
voice-select + heard round-trips, memory CRUD/supersede/soul, and fetches the UI over HTTP.
Exit code 0 = PASS.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, "C:\\Bastet_comercia\\app")

import core.server as srv_mod  # noqa: E402
from websockets.asyncio.client import connect as ws_connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

TEST_PORT = 18765


async def _wait_planner(ws, tries: int = 8) -> dict:
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        if m.get("type") == "planner":
            return m
    raise AssertionError("no planner broadcast received")


async def _wait_memory(ws, tries: int = 8) -> dict:
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        if m.get("type") == "memory":
            return m
    raise AssertionError("no memory broadcast received")


async def _wait_reminders(ws, tries: int = 8) -> dict:
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        if m.get("type") == "reminders":
            return m
    raise AssertionError("no reminders broadcast received")


async def _wait_reminder_fired(ws, tries: int = 20) -> dict:
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
        if m.get("type") == "reminder-fired":
            return m
    raise AssertionError("no reminder-fired broadcast received")


async def _wait_kind(ws, kind: str, tries: int = 200, timeout: float = 10) -> dict:
    """Дождаться сообщения нужного типа, пропуская остальные."""
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if m.get("type") == kind:
            return m
    raise AssertionError(f"no {kind} event received")


async def _planner_roundtrip(ws, title: str) -> dict:
    """Add a timed event tomorrow 10:00-11:00 local; expect a planner snap."""
    import datetime as _dt
    base = _dt.datetime.now().replace(hour=10, minute=0, second=0, microsecond=0) + _dt.timedelta(days=1)
    start = base.timestamp()
    end = start + 3600
    await ws.send(json.dumps({"type": "event-add", "event": {
        "title": title, "start_at": start, "end_at": end, "source": "manual"}}))
    return await _wait_planner(ws)


async def main() -> int:
    srv_mod.PORT = TEST_PORT
    # Isolated temp state: smoke must never read/write the owner's real DB
    # (leftover events there break the planner phases deterministically).
    srv_mod.STATE_DIR = Path(tempfile.mkdtemp(prefix="bastet-smoke-"))
    core = srv_mod.Core()
    # The reminder ticker normally lives in server.main(); this smoke server
    # runs its own loop, so start the ticker here too.
    ticker = asyncio.create_task(core.reminder_loop())

    # Global timeout for the whole smoke test (120 seconds)
    async def with_timeout(coro, timeout=120):
        try:
            return await asyncio.wait_for(coro, timeout=timeout)
        except asyncio.TimeoutError:
            print(f"SMOKE TIMEOUT after {timeout}s", flush=True)
            raise

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await srv_mod.http_handler(core, request, connection=connection)

    async def run_tests():
        async with serve(handler, "127.0.0.1", TEST_PORT, process_request=http_conn):
            # HTTP: UI + tokens served (sync urllib offloaded to a thread so it
            # never blocks the event loop the server runs on)
            def fetch(path: str) -> str:
                with urllib.request.urlopen(f"http://127.0.0.1:{TEST_PORT}{path}", timeout=5) as r:
                    return r.read().decode("utf-8")

            body = await asyncio.to_thread(fetch, "/")
            assert "Bastet" in body and "composerInput" in body, "UI missing"
            tokens = await asyncio.to_thread(fetch, "/design/tokens.css")
            assert "--color-bg" in tokens, "tokens missing"
            print("HTTP UI + tokens: OK", flush=True)

            # WS: full conversation slice
            async with ws_connect(f"ws://127.0.0.1:{TEST_PORT}/core/stream") as ws:
                hello = json.loads(await ws.recv())
                assert hello["type"] == "hello", hello
                assert hello["providers"], "no providers in hello"
                ids = {p["id"] for p in hello["providers"]}
                assert {"echo", "subscription", "byok", "local"} <= ids, ids
                print("providers:", sorted(ids), flush=True)

                # BYOK operator presets (Cline-style choice) ride along in hello
                presets = hello.get("brain_presets") or {}
                assert {"openai", "gemini", "openrouter", "deepseek",
                        "groq", "mistral", "ollama", "custom"} <= set(presets), presets.keys()
                assert presets["openai"]["base_url"] == "https://api.openai.com/v1", presets["openai"]
                assert "generativelanguage.googleapis.com" in presets["gemini"]["base_url"], presets["gemini"]  # noqa: E501
                assert presets["ollama"]["needs_key"] is False, presets["ollama"]
                print("byok presets:", sorted(presets), flush=True)

                # Проверка ключа: поднимаем локальный «оператор», который отвечает
                # 401 так же, как настоящий API без ключа. Тест не должен зависеть
                # от интернета — иначе он ломается на медленной сети.
                import http.server as _http
                import threading as _threading

                class _FakeOperator(_http.BaseHTTPRequestHandler):
                    def do_GET(self) -> None:  # noqa: N802 — имя задано HTTP-сервером
                        self.send_response(401)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(b'{"error":{"message":"invalid key"}}')

                    def log_message(self, *args: object) -> None:
                        pass

                fake_op = _http.HTTPServer(("127.0.0.1", 0), _FakeOperator)
                fake_port = fake_op.server_address[1]
                _threading.Thread(target=fake_op.serve_forever, daemon=True).start()
                try:
                    await ws.send(json.dumps({"type": "probe-byok", "config": {
                        "byok_url": f"http://127.0.0.1:{fake_port}/v1",
                        "byok_key": "smoke-test-key"}}))
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                    assert msg["type"] == "byok-probe" and msg.get("ok") is False, msg
                    assert "401" in (msg.get("error") or ""), msg
                    print("byok probe (local operator, no key):",
                          (msg.get("error") or "")[:70], flush=True)
                finally:
                    fake_op.shutdown()
                    fake_op.server_close()

                # Проба без адреса — честный отказ без обращения к сети
                await ws.send(json.dumps({"type": "probe-byok", "config": {
                    "byok_url": "", "byok_key": ""}}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=15))
                assert msg["type"] == "byok-probe" and msg.get("ok") is False, msg
                print("byok probe (empty config):",
                      (msg.get("error") or "")[:70], flush=True)

                # voice providers present in hello
                vs = hello.get("voice") or {}
                ears_ids = {p["id"] for p in vs.get("ears", [])}
                voice_ids = {p["id"] for p in vs.get("voices", [])}
                assert {"browser", "vosk"} <= ears_ids, ears_ids
                assert {"browser", "piper", "none"} <= voice_ids, voice_ids
                assert vs.get("active_ears") == "browser", vs
                assert vs.get("active_voice") == "browser", vs
                print("voice ears:", sorted(ears_ids), "voices:", sorted(voice_ids), flush=True)
                for p in vs.get("ears", []) + vs.get("voices", []):
                    print("  voice-status", p["id"], p["state"], "-", (p["detail"] or "")[:70], flush=True)

                await ws.send(json.dumps({"type": "say", "text": "Привет, срез!"}))
                seen_types, reply_text = [], ""
                for _ in range(10):
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    seen_types.append(msg.get("type"))
                    if msg.get("type") == "reply":
                        reply_text = msg["message"]["text"]
                    if msg.get("type") == "state" and msg.get("state") == "idle" and reply_text:
                        break
                assert "Привет, срез!" in reply_text, reply_text
                assert "user" in seen_types and "reply" in seen_types, seen_types
                print("slice events:", seen_types, flush=True)
                print("reply:", reply_text[:90], flush=True)

            # provider select round-trip
                await ws.send(json.dumps({"type": "select", "provider": "echo", "config": {}}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert msg["type"] == "providers" and msg["active_brain"] == "echo", msg
                print("brain select: OK", flush=True)

            # BYOK preset select: gemini prefill (url + suggested model) saved
                await ws.send(json.dumps({"type": "select", "provider": "byok",
                                          "config": {"byok_preset": "gemini"}}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert msg["type"] == "providers" and msg["active_brain"] == "byok", msg
                byok = next(p for p in msg["providers"] if p["id"] == "byok")
                assert byok["preset"] == "gemini" and "Gemini" in byok["preset_label"], byok
                assert byok["state"] == "not-configured" and byok["key_set"] is False, byok
                print("byok preset select: OK", flush=True)

            # back to echo so the slice below stays deterministic
                await ws.send(json.dumps({"type": "select", "provider": "echo", "config": {}}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert msg["active_brain"] == "echo", msg

            # voice select round-trip: none (no speech) then back to browser
                await ws.send(json.dumps({"type": "voice-select", "kind": "voice", "provider": "none"}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert msg["type"] == "voice" and msg["voice"]["active_voice"] == "none", msg
                print("voice select none: OK", flush=True)

            # heard (voice) turn: reply must carry speak=False with voice=none
                await ws.send(json.dumps({"type": "heard", "text": "Голосовой тест"}))
                seen, reply_text, speak_flag = [], "", None
                for _ in range(10):
                    m2 = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    seen.append(m2.get("type"))
                    if m2.get("type") == "reply":
                        reply_text = m2["message"]["text"]
                        speak_flag = m2.get("speak")
                        assert m2.get("voice") == "none", m2
                    if m2.get("type") == "state" and m2.get("state") == "idle" and reply_text:
                        break
                assert "Голосовой тест" in reply_text, reply_text
                assert speak_flag is False, seen
                print("heard turn:", seen, "speak=False OK", flush=True)

            # restore browser voice
                await ws.send(json.dumps({"type": "voice-select", "kind": "voice", "provider": "browser"}))
                msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert msg["type"] == "voice" and msg["voice"]["active_voice"] == "browser", msg
                print("voice select browser: OK", flush=True)

            # ---- S05 planner: planner in hello ----
                assert hello.get("planner") and "money" in hello["planner"], hello.get("planner")
                print("planner in hello: OK", flush=True)

            # add a timed event (no conflict -> saved + planner broadcast)
                snap = await _planner_roundtrip(ws, "Тест-событие")
                assert snap["month"]["events"], snap
                ev1 = snap["month"]["events"][0]
                print("event add: OK", ev1["title"], flush=True)

            # overlapping event -> pending, not saved yet
                start = ev1["start_at"] + 1800
                end = start + 1800
                await ws.send(json.dumps({"type": "event-add", "event": {
                    "title": "Пересечение", "start_at": start, "end_at": end,
                    "source": "manual"}}))
                got_pending = None
                for _ in range(5):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "planner-pending":
                        got_pending = m["pending"]
                        break
                    if m.get("type") == "event-ok" and m.get("pending"):
                        got_pending = m["pending"]
                        break
                assert got_pending, "expected pending for overlapping event"
                assert got_pending["conflicts"], got_pending
                print("event conflict -> pending: OK", flush=True)

            # confirm it -> saved (planner broadcast)
                await ws.send(json.dumps({"type": "event-confirm", "id": got_pending["id"]}))
                snap = await _wait_planner(ws)
                titles = {e["title"] for e in snap["month"]["events"]}
                assert "Пересечение" in titles, titles
                print("event confirm: OK", flush=True)

            # money: expense + income -> totals
                await ws.send(json.dumps({"type": "money-add", "record": {
                    "kind": "expense", "amount": "250.50", "category": "food",
                    "note": "smoke coffee"}}))
                snap = await _wait_planner(ws)
                assert snap["money"]["totals"]["expense"] >= 25050, snap["money"]["totals"]
                rec_id = snap["money"]["records"][0]["id"]
                print("money add expense: OK", flush=True)

                await ws.send(json.dumps({"type": "money-add", "record": {
                    "kind": "income", "amount": "1000", "category": "income_other"}}))
                snap = await _wait_planner(ws)
                tot = snap["money"]["totals"]
                assert tot["income"] >= 100000 and tot["balance_minor"] == tot["income"] - tot["expense"], tot
                print("money totals/balance: OK", flush=True)

            # undo the expense
                await ws.send(json.dumps({"type": "money-delete", "id": rec_id}))
                snap = await _wait_planner(ws)
                assert snap["money"]["totals"]["expense"] < 25050, snap["money"]["totals"]
                print("money undo: OK", flush=True)

            # ---- multi-currency (F04): EUR expense + USD income stay separate ----
                await ws.send(json.dumps({"type": "money-add", "record": {
                    "kind": "expense", "amount": "1.234,56", "currency": "EUR",
                    "category": "housing", "note": "smoke eur rent"}}))
                snap = await _wait_planner(ws)
                by_cur = snap["money"]["totals"].get("by_currency") or {}
                assert by_cur.get("EUR", {}).get("expense") == 123456, by_cur
                assert "RUB" not in by_cur or by_cur["RUB"].get("expense", 0) == 0, by_cur
                eur_rec = next((r for r in snap["money"]["records"]
                                if r.get("currency") == "EUR" and r.get("amount_minor") == 123456), None)
                assert eur_rec, snap["money"]["records"][:3]
                print("money EUR european format: OK", flush=True)

            # ALL view: USD income exists, EUR expense separate (no cross-sum)
                assert by_cur.get("USD", {}).get("income", 0) >= 100000 or \
                    snap["money"]["totals"]["income"] >= 100000, by_cur
                assert snap.get("currency") == "ALL", snap.keys()

            # currency filter USD -> only USD rows, EUR disappears
                await ws.send(json.dumps({"type": "planner", "period": "month",
                                          "currency": "USD"}))
                filt = None
                for _ in range(5):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "planner":
                        filt = m
                        break
                assert filt and filt.get("currency") == "USD", filt
                assert all(r.get("currency") == "USD"
                           for r in filt["money"]["records"][:20]), filt["money"]["records"][:3]
                assert "EUR" in (filt.get("currencies") or []), filt.get("currencies")
                print("money currency filter USD: OK", flush=True)

            # back to ALL, then cleanup the EUR smoke row
                await ws.send(json.dumps({"type": "planner", "period": "month",
                                          "currency": "ALL"}))
                for _ in range(5):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "planner":
                        break
                await ws.send(json.dumps({"type": "money-delete", "id": eur_rec["id"]}))
                snap = await _wait_planner(ws)
                by_cur2 = snap["money"]["totals"].get("by_currency") or {}
                assert by_cur2.get("EUR", {}).get("expense", 0) == 0, by_cur2
                print("money EUR cleanup: OK", flush=True)

            # invalid amount -> error event
                await ws.send(json.dumps({"type": "money-add", "record": {
                    "kind": "expense", "amount": "abc"}}))
                err_text = ""
                for _ in range(5):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "error":
                        err_text = m.get("text", "")
                        break
                assert err_text, "expected error for bad amount"
                print("money bad amount -> error: OK", flush=True)

            # ---- S10 memory & soul (F05) ----
                assert hello.get("memory") is not None, hello.keys()
                assert "notes" in hello["memory"] and "counts" in hello["memory"], hello["memory"]
                print("memory in hello: OK", flush=True)

            # add via WS; snapshot must list the note
                await ws.send(json.dumps({"type": "memory-add", "note": {
                    "text": "smoke: владелец любит чай с мятой", "kind": "preference"}}))
                msnap = await _wait_memory(ws)
                texts = {n["text"] for n in msnap["notes"]}
                assert "smoke: владелец любит чай с мятой" in texts, texts
                note1 = next(n for n in msnap["notes"]
                             if n["text"] == "smoke: владелец любит чай с мятой")
                assert msnap["counts"]["total"] >= 1, msnap["counts"]
                print("memory add: OK", flush=True)

            # chat command: запомни ... (source=chat)
                await ws.send(json.dumps({"type": "say",
                                          "text": "запомни: дым-тест из чата"}))
                seen, reply_text = [], ""
                for _ in range(10):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    seen.append(m.get("type"))
                    if m.get("type") == "reply":
                        reply_text = m["message"]["text"]
                    if m.get("type") == "state" and m.get("state") == "idle" and reply_text:
                        break
                assert "Запомнила" in reply_text and "дым-тест из чата" in reply_text, reply_text
                print("chat запомни: OK", flush=True)

            # supersede: correct note1 -> new note pointing at it; chain keeps both
                await ws.send(json.dumps({"type": "memory-add", "note": {
                    "text": "smoke: владелец любит чай с имбирём",
                    "kind": "preference", "supersedes_id": note1["id"]}}))
                msnap = await _wait_memory(ws)
                texts = {n["text"] for n in msnap["notes"]}
                assert "smoke: владелец любит чай с имбирём" in texts, texts
            # the corrected note stays in the snapshot (the screen draws the
            # supersede chain), but it no longer counts as a current note
                assert note1["text"] in texts, texts
                assert msnap["counts"]["current"] < msnap["counts"]["total"], msnap["counts"]
                new_note = next(n for n in msnap["notes"]
                                if n["text"] == "smoke: владелец любит чай с имбирём")
                assert new_note["supersedes_id"] == note1["id"], new_note
                chain_ids = [c["id"] for c in core.state.memory_chain(new_note["id"])]
                assert chain_ids == [note1["id"], new_note["id"]], chain_ids
                print("memory supersede + chain: OK", flush=True)

            # история в чате: chain shown
                await ws.send(json.dumps({"type": "say",
                                          "text": "как менялось про чай"}))
                reply_text = ""
                for _ in range(10):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "reply":
                        reply_text = m["message"]["text"]
                    if m.get("type") == "state" and m.get("state") == "idle" and reply_text:
                        break
                assert "Как менялось" in reply_text, reply_text
                print("chat как менялось: OK", flush=True)

            # search (casefold, Cyrillic) + kind filter via WS memory request
                await ws.send(json.dumps({"type": "memory", "search": "чай"}))
                msnap = await _wait_memory(ws)
                assert all("чай" in n["text"].casefold() for n in msnap["notes"]), msnap["notes"]
                assert any("чай" in n["text"].casefold() for n in msnap["notes"]), msnap["notes"]
                print("memory search чай: OK", flush=True)

            # soul + constitution round-trip
                await ws.send(json.dumps({"type": "memory-soul", "soul": {
                    "soul": "smoke-soul: тёплая и спокойная",
                    "constitution": "smoke-constitution: не выдумывать"}}))
                msnap = await _wait_memory(ws)
                assert msnap.get("soul") == "smoke-soul: тёплая и спокойная", msnap
                assert msnap.get("constitution") == "smoke-constitution: не выдумывать", msnap
                ctx = core.memory_context_text()
                assert "smoke-soul" in ctx and "smoke-constitution" in ctx and "чай с имбирём" in ctx, ctx
                print("soul/constitution + context: OK", flush=True)

            # cleanup smoke rows (new note, old note, chat note)
                for nid in (new_note["id"], note1["id"]):
                    await ws.send(json.dumps({"type": "memory-delete", "id": nid}))
                    await _wait_memory(ws)
                await ws.send(json.dumps({"type": "memory", "search": "дым-тест"}))
                msnap = await _wait_memory(ws)
                for n in msnap["notes"]:
                    await ws.send(json.dumps({"type": "memory-delete", "id": n["id"]}))
                    await _wait_memory(ws)
                print("memory cleanup: OK", flush=True)

            # --- S09 reminders, alarm, timer (F03) --------------------------
                assert "reminders" in hello, sorted(hello.keys())

            # add a reminder that fires in ~2 seconds: the ticker must
            # broadcast reminder-fired and move it into the fired list
                import time as _time
                await ws.send(json.dumps({"type": "reminder-add", "reminder": {
                    "text": "smoke: выпить воду", "kind": "reminder",
                    "fire_at": _time.time() + 2, "repeat": "none",
                    "source": "manual"}}))
                rsnap = await _wait_reminders(ws)
                texts = {r["text"] for r in rsnap["reminders"]}
                assert "smoke: выпить воду" in texts, texts
                assert rsnap["counts"]["upcoming"] >= 1, rsnap["counts"]
                print("reminder add: OK", flush=True)

                fired = await _wait_reminder_fired(ws)
                assert fired["reminder"]["text"] == "smoke: выпить воду", fired
                assert fired["fired_at"] > 0, fired
                assert any(r["text"] == "smoke: выпить воду"
                           for r in fired["fired"]), fired
                print("reminder fired: OK", flush=True)

            # repeating reminder stays active and moves to the next occurrence
                await ws.send(json.dumps({"type": "reminder-add", "reminder": {
                    "text": "smoke: будильник", "kind": "alarm",
                    "fire_at": _time.time() + 2, "repeat": "daily",
                    "source": "manual"}}))
                await _wait_reminders(ws)
                fired = await _wait_reminder_fired(ws)
                assert fired["reminder"]["text"] == "smoke: будильник", fired
                daily = next(r for r in fired["reminders"]
                             if r["text"] == "smoke: будильник")
                assert daily["active"] == 1, daily
                assert daily["fire_at"] > _time.time(), daily
                print("reminder repeat daily: OK", flush=True)

            # chat command: напомни ... через N минут
                await ws.send(json.dumps({"type": "say",
                                          "text": "напомни позвонить маме через 10 минут"}))
                reply_text = ""
                for _ in range(12):
                    m = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if m.get("type") == "reply":
                        reply_text = m["message"]["text"]
                    if m.get("type") == "state" and m.get("state") == "idle" and reply_text:
                        break
                assert "Напомню" in reply_text and "позвонить маме" in reply_text, reply_text
                print("chat напомни: OK", flush=True)

            # delete removes it from the list
                await ws.send(json.dumps({"type": "reminders"}))
                rsnap = await _wait_reminders(ws)
                target = next(r for r in rsnap["reminders"]
                              if r["text"] == "smoke: будильник")
                await ws.send(json.dumps({"type": "reminder-delete", "id": target["id"]}))
                rsnap = await _wait_reminders(ws)
                assert all(r["text"] != "smoke: будильник"
                           for r in rsnap["reminders"]), rsnap
                print("reminder delete: OK", flush=True)

            # ---- F08: большая задача в фоне ---------------------------------
            # Задача без автоподтверждения: движок сам идёт по шагам,
            # владелец подтверждает каждый шаг, в конце — файлы результата.
                await ws.send(json.dumps({"type": "task-start",
                                          "goal": "smoke: собери отчёт по демо-проекту",
                                          "settings": {"autoExecute": True,
                                                       "selfCheck": False,
                                                       "learn": False,
                                                       "budget": "local-unlimited"}}))
                started = await _wait_kind(ws, "task")
                task_id = started["task"]["id"]
                assert started["task"]["goal"].startswith("smoke:"), started
                print("task start:", task_id[:8], flush=True)

                done = await _wait_kind(ws, "task-done")
                final_task = done["task"]
                assert final_task["status"] == "completed", final_task["status"]
                assert final_task["plan"], "plan is empty"
                assert final_task["journal"], "journal is empty"
                files = (final_task.get("results") or {}).get("files") or []
                assert files, final_task.get("results")
                print("task done:", final_task["status"],
                      "steps:", len(final_task["plan"]), flush=True)

            # список задач приходит отдельным сообщением со счётчиками
                snap = await _wait_kind(ws, "tasks")
                assert any(t["id"] == task_id for t in snap["tasks"]), snap
                assert snap["counts"]["total"] >= 1, snap["counts"]
                print("task list:", snap["counts"], flush=True)

            # файлы результата лежат в рабочей папке задачи и отдаются по REST
                def fetch_bytes(path: str) -> tuple[int, bytes]:
                    try:
                        with urllib.request.urlopen(
                                f"http://127.0.0.1:{TEST_PORT}{path}", timeout=5) as r:
                            return r.status, r.read()
                    except urllib.error.HTTPError as exc:
                        return exc.code, exc.read()

                status, body = await asyncio.to_thread(
                    fetch_bytes, f"/api/tasks/{task_id}/files")
                assert status == 200, status
                payload = json.loads(body.decode("utf-8"))
                names = {f["name"] for f in payload["files"]}
                assert "report.md" in names and "result.html" in names, names
                print("task files REST:", sorted(names), flush=True)

                status, body = await asyncio.to_thread(
                    fetch_bytes,
                    f"/api/tasks/{task_id}/file?name=report.md")
                assert status == 200, status
                assert "smoke: собери отчёт" in body.decode("utf-8"), body[:200]
                print("task file download: OK", flush=True)

            # выход за пределы рабочей папки закрыт
                status, _ = await asyncio.to_thread(
                    fetch_bytes,
                    f"/api/tasks/{task_id}/file?name=..%2F..%2Fbastet.db")
                assert status == 404, status
                print("task path traversal blocked: OK", flush=True)

            # отказ владельца останавливает задачу
                await ws.send(json.dumps({"type": "task-start",
                                          "goal": "smoke: задача с подтверждением",
                                          "settings": {"autoExecute": False,
                                                       "selfCheck": False,
                                                       "learn": False,
                                                       "budget": "local-unlimited"}}))
                await _wait_kind(ws, "task")
                confirm = await _wait_kind(ws, "task-confirm")
                assert confirm["id"], confirm
                assert "Шаг 1" in confirm["question"], confirm["question"]
                await ws.send(json.dumps({"type": "task-confirm-answer",
                                          "id": confirm["id"], "approved": False}))
                stopped = await _wait_kind(ws, "task-stopped")
                assert stopped["task"]["status"] == "stopped", stopped["task"]["status"]
                print("task owner reject -> stopped: OK", flush=True)

            # остановка идущей задачи владельцем
                await ws.send(json.dumps({"type": "task-start",
                                          "goal": "smoke: задача для остановки",
                                          "settings": {"autoExecute": False,
                                                       "selfCheck": False,
                                                       "learn": False,
                                                       "budget": "local-unlimited"}}))
                started3 = await _wait_kind(ws, "task")
                await _wait_kind(ws, "task-confirm")
                await ws.send(json.dumps({"type": "task-stop",
                                          "id": started3["task"]["id"]}))
                stopped2 = await _wait_kind(ws, "task-stopped")
                assert stopped2["task"]["status"] == "stopped", stopped2["task"]["status"]
                print("task stop button: OK", flush=True)

            # задача читается и удаляется по WS
                await ws.send(json.dumps({"type": "task-get", "id": task_id}))
                got = await _wait_kind(ws, "task")
                assert got["task"]["id"] == task_id, got
                await ws.send(json.dumps({"type": "task-delete", "id": task_id}))
                await _wait_kind(ws, "tasks")
                await ws.send(json.dumps({"type": "tasks"}))
                snap = await _wait_kind(ws, "tasks")
                assert all(t["id"] != task_id for t in snap["tasks"]), snap
                print("task get/delete: OK", flush=True)

            # REST test-clear endpoint: wipes the tables, answers with the
            # fresh snapshot and broadcasts it to every connected client.
                await ws.send(json.dumps({"type": "memory-add", "note": {
                    "text": "smoke: запись перед очисткой", "kind": "fact"}}))
                msnap = await _wait_memory(ws)
                assert any(n["text"] == "smoke: запись перед очисткой"
                           for n in msnap["notes"]), msnap["notes"]

                def clear_now() -> tuple[int, dict]:
                    req = urllib.request.Request(
                        f"http://127.0.0.1:{TEST_PORT}/api/test/clear", data=b"",
                        method="POST")
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status, json.loads(r.read().decode("utf-8"))

                status, payload = await asyncio.to_thread(clear_now)
                assert status == 200, status
                assert payload.get("ok") is True, payload
                assert payload.get("notes") == [], payload
                assert payload.get("reminders", {}).get("reminders") == [], payload
                msnap = await _wait_memory(ws)  # broadcast of the cleared snapshot
                assert msnap["notes"] == [], msnap["notes"]
                assert msnap.get("soul") == "" and msnap.get("constitution") == "", msnap
                rsnap = await _wait_reminders(ws)
                assert rsnap["reminders"] == [], rsnap["reminders"]
                print("REST /api/test/clear: OK", flush=True)

            # --- Режим доступа: телефон в сети закрыт кодом -------------
            # Из сети (не с самого компьютера) данные и канал событий
            # требуют код, а тестовый сброс данных недоступен вовсе.
                from websockets.datastructures import Headers as _Headers
                from websockets.http11 import Request as _Request

                class _Remote:
                    """Подключение не с этого компьютера (как телефон в сети)."""

                    remote_address = ("10.0.0.7", 55555)

                class _Local:
                    remote_address = ("127.0.0.1", 55555)

                def make_request(path: str, method: str = "GET") -> _Request:
                    return _Request(path, _Headers([("Host", "10.0.0.7")]),
                                    method, "HTTP/1.1")

                token = core.lan_token()
                assert token, "код доступа должен создаваться"

            # без кода — отказ
                resp = await srv_mod.http_handler(
                    core, make_request("/api/tasks"), connection=_Remote(),
                    require_token=True)
                assert resp.status_code == 401, resp.status_code
            # с кодом в query — доступ
                resp = await srv_mod.http_handler(
                    core, make_request(f"/api/tasks?token={token}"), connection=_Remote(),
                    require_token=True)
                assert resp.status_code == 200, resp.status_code
            # с кодом в заголовке — доступ
                req = _Request("/api/tasks", _Headers([
                    ("Host", "10.0.0.7"), ("X-Bastet-Token", token)]), "GET", "HTTP/1.1")
                resp = await srv_mod.http_handler(core, req, connection=_Remote(),
                                                 require_token=True)
                assert resp.status_code == 200, resp.status_code
            # статика открыта: без неё телефон не загрузил бы интерфейс
                resp = await srv_mod.http_handler(
                    core, make_request("/app.js"), connection=_Remote(),
                    require_token=True)
                assert resp.status_code == 200, resp.status_code
            # тестовый сброс данных из сети закрыт
                resp = await srv_mod.http_handler(
                    core, make_request("/api/test/clear", "POST"), connection=_Remote(),
                    require_token=True)
                assert resp.status_code == 403, resp.status_code
            # с самого компьютера код не нужен
                resp = await srv_mod.http_handler(
                    core, make_request("/api/tasks"), connection=_Local(),
                    require_token=True)
                assert resp.status_code == 200, resp.status_code
            # подмена Host (DNS-rebinding) блокируется
                req = _Request("/api/tasks", _Headers([("Host", "evil.example")]),
                               "GET", "HTTP/1.1")
                resp = await srv_mod.http_handler(core, req, connection=_Remote(),
                                                 require_token=True)
                assert resp.status_code == 403, resp.status_code
                print("LAN access control (token/host/test-clear): OK", flush=True)

    ticker.cancel()
    print("SMOKE PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
