"""Smoke test for «Руки» (tool-calling) — релиз 1, тонкий срез.

Сценарии (демо-мозг EchoBrain, детерминированный fallback):
1. hello содержит реестр умений (9 штук, у money_add ask=true по умолчанию);
2. «посчитай 2+2» → calc выполняется без подтверждения → reply «Результат: 4»;
3. «запиши расход: продукты 40 долларов» → tool-confirm → «Разрешить» →
   запись в учёте (planner) + ответ;
4. «запиши доход 100 долларов» → tool-confirm → «Отклонить» → записи нет;
5. выключение calc через tools-config → та же фраза отвечает без инструмента.

Exit code 0 = PASS.
"""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, "C:\\Bastet_comercia\\app")

import core.server as srv_mod  # noqa: E402
from websockets.asyncio.client import connect as ws_connect  # noqa: E402
from websockets.asyncio.server import serve  # noqa: E402

TEST_PORT = 18766


async def _wait_kind(ws, kind: str, tries: int = 60, timeout: float = 15) -> dict:
    """Дождаться сообщения нужного типа, пропуская остальные."""
    for _ in range(tries):
        m = json.loads(await asyncio.wait_for(ws.recv(), timeout=timeout))
        if m.get("type") == kind:
            return m
    raise AssertionError(f"no {kind} event received")


async def main() -> int:
    srv_mod.PORT = TEST_PORT
    # Изолированная БД: тест никогда не трогает реальные данные владельца.
    srv_mod.STATE_DIR = Path(tempfile.mkdtemp(prefix="bastet-tools-"))
    core = srv_mod.Core()

    async def handler(ws):
        await core.handle_ws(ws)

    async def http_conn(connection, request):
        return await srv_mod.http_handler(core, request, connection=connection)

    async def run_tests() -> None:
        async with serve(handler, "127.0.0.1", TEST_PORT, process_request=http_conn):
            async with ws_connect(f"ws://127.0.0.1:{TEST_PORT}/core/stream") as ws:
                # --- 1. hello: реестр умений ---------------------------------
                hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                assert hello.get("type") == "hello", "no hello"
                tools = {t["id"]: t for t in hello.get("tools", {}).get("tools", [])}
                assert len(tools) == 9, f"ожидалось 9 умений, получено {len(tools)}"
                for tid in ("money_add", "reminder_set", "task_add", "calendar_list",
                            "note_save", "client_note", "calc", "weather", "web_search"):
                    assert tid in tools, f"нет умения {tid}"
                assert tools["money_add"]["enabled"] and tools["money_add"]["ask"], \
                    "money_add по умолчанию включено со спросом разрешения"
                assert tools["calc"]["enabled"] and not tools["calc"]["ask"], \
                    "calc по умолчанию включено без спроса"
                print("1. hello + реестр умений: OK", flush=True)

                # --- 2. calc: выполнение без подтверждения -------------------
                await ws.send(json.dumps({"type": "say", "text": "посчитай 2+2"}))
                executed = await _wait_kind(ws, "tool-executed")
                assert executed["tool"] == "calc" and executed["ok"], \
                    f"calc не выполнился: {executed}"
                reply = await _wait_kind(ws, "reply")
                assert "4" in reply["message"]["text"], \
                    f"в ответе нет результата: {reply['message']['text']}"
                await _wait_kind(ws, "state")
                print("2. calc без подтверждения: OK", flush=True)

                # --- 3. расход: подтверждение → запись в учёте ---------------
                await ws.send(json.dumps({
                    "type": "say",
                    "text": "запиши расход: продукты 40 долларов"}))
                confirm = await _wait_kind(ws, "tool-confirm")
                assert confirm["tool"] == "money_add", \
                    f"ожидался tool-confirm money_add: {confirm}"
                assert "40" in confirm["question"], confirm["question"]
                await ws.send(json.dumps({"type": "tool-confirm-answer",
                                          "id": confirm["id"], "approved": True}))
                executed = await _wait_kind(ws, "tool-executed")
                assert executed["tool"] == "money_add" and executed["ok"], executed
                planner = await _wait_kind(ws, "planner")
                records = [r for r in planner["money"]["records"]
                           if r["kind"] == "expense" and r["amount_minor"] == 4000
                           and r["currency"] == "USD"]
                assert records, "расход 40 USD не попал в учёт"
                assert records[0]["category"] == "food", records[0]["category"]
                reply = await _wait_kind(ws, "reply")
                assert "40" in reply["message"]["text"], reply["message"]["text"]
                print("3. расход -> подтверждение -> учёт: OK", flush=True)

                # --- 4. отказ владельца: записи нет --------------------------
                await ws.send(json.dumps({
                    "type": "say",
                    "text": "запиши доход 100 долларов"}))
                confirm = await _wait_kind(ws, "tool-confirm")
                assert confirm["tool"] == "money_add"
                await ws.send(json.dumps({"type": "tool-confirm-answer",
                                          "id": confirm["id"], "approved": False}))
                # Planner уходит раньше reply (снимки экранов шлются в
                # _run_tool_calls до финального ответа).
                planner = await _wait_kind(ws, "planner")
                reply = await _wait_kind(ws, "reply")
                assert "отклонил" in reply["message"]["text"].lower(), \
                    reply["message"]["text"]
                # Ни одного income 100 USD в учёте быть не должно.
                incomes = [r for r in planner["money"]["records"]
                           if r["kind"] == "income" and r["amount_minor"] == 10000]
                assert not incomes, "отклонённый доход всё равно записан!"
                print("4. отказ владельца — записи нет: OK", flush=True)

                # --- 5. tools-config: выключение умения ----------------------
                await ws.send(json.dumps({"type": "tools-config", "id": "calc",
                                          "enabled": False, "ask": False}))
                snap = await _wait_kind(ws, "tools")
                calc = [t for t in snap["tools"] if t["id"] == "calc"][0]
                assert not calc["enabled"], "calc не выключился"
                await ws.send(json.dumps({"type": "say", "text": "посчитай 2+2"}))
                reply = await _wait_kind(ws, "reply")
                assert "Вы сказали" in reply["message"]["text"], \
                    f"выключенное умение сработало: {reply['message']['text']}"
                print("5. выключение умения: OK", flush=True)

                # --- 6. погода на «Календаре»: WS round-trip без сети --------
                orig_weather = srv_mod._weather_now
                calls = {"n": 0}

                def fake_weather(city):
                    calls["n"] += 1
                    return {"ok": True, "summary": f"Тест: в городе {city} +7°C"}

                srv_mod._weather_now = fake_weather
                try:
                    await ws.send(json.dumps({"type": "weather",
                                              "city": "Тестград"}))
                    w = await _wait_kind(ws, "weather")
                    assert w["ok"] and "Тестград" in w["summary"], w
                    assert not w["cached"], "первый запрос не должен браться из кэша"
                    # Второй запрос того же города — из кэша (wttr.in не дёргаем).
                    await ws.send(json.dumps({"type": "weather"}))
                    w2 = await _wait_kind(ws, "weather")
                    assert w2["ok"] and w2["cached"], w2
                    assert calls["n"] == 1, f"кэш не сработал: {calls}"
                    # Город сохранился — запрос без города использует его.
                    await ws.send(json.dumps({"type": "weather"}))
                    w3 = await _wait_kind(ws, "weather")
                    assert w3["ok"] and "Тестград" in w3.get("city", ""), w3
                finally:
                    srv_mod._weather_now = orig_weather
                print("6. погода на планировщике: OK", flush=True)

                print("TOOLS SMOKE: PASS", flush=True)

    ticker = asyncio.create_task(core.reminder_loop())
    try:
        await asyncio.wait_for(run_tests(), timeout=90)
    finally:
        ticker.cancel()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except AssertionError as exc:
        print("TOOLS SMOKE FAIL: " + str(exc), flush=True)
        sys.exit(1)