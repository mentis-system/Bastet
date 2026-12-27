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

                # --- 6. вкладка «Погода»: виджет, кэш, наблюдение, гео -------
                orig_detail = srv_mod._weather_detail
                calls = {"n": 0}

                def fake_detail(location):
                    calls["n"] += 1
                    return {"ok": True, "city": location,
                            "current": {"temp": 7, "feels": 5, "humidity": 80,
                                        "wind": 10, "desc": "тест"},
                            "today": {"date": "2026-12-26", "max": 8, "min": 2,
                                      "hourly": [{"t": "03:00", "temp": 7,
                                                  "desc": "тест"}]},
                            "days": [{"date": "2026-12-26", "max": 8, "min": 2,
                                      "desc": "тест"}],
                            "summary": f"Тест: в городе {location} +7°C"}

                srv_mod._weather_detail = fake_detail
                try:
                    # 6a. город: структурированный ответ (виджет)
                    await ws.send(json.dumps({"type": "weather",
                                              "city": "Тестград, Тестания"}))
                    w = await _wait_kind(ws, "weather")
                    assert w["ok"] and "Тестград" in w["city"], w
                    assert w["today"]["hourly"] and w["days"], w
                    assert not w["cached"], "первый запрос не из кэша"
                    # 6b. второй запрос — из кэша (wttr.in не дёргаем)
                    await ws.send(json.dumps({"type": "weather"}))
                    w2 = await _wait_kind(ws, "weather")
                    assert w2["ok"] and w2["cached"], w2
                    assert calls["n"] == 1, f"кэш не сработал: {calls}"
                    # 6c. города наблюдения: add -> list -> remove
                    await ws.send(json.dumps({"type": "weather-watch",
                                              "op": "add", "city": "Дублин",
                                              "country": "Ирландия"}))
                    ww = await _wait_kind(ws, "weather-watch")
                    assert ww["ok"] and any(c["city"] == "Дублин"
                                            for c in ww["cities"]), ww
                    await ws.send(json.dumps({"type": "weather-watch",
                                              "op": "remove", "city": "Дублин"}))
                    ww2 = await _wait_kind(ws, "weather-watch")
                    assert not any(c["city"] == "Дублин" for c in ww2["cities"]), ww2
                    # 6d. геолокация: координаты сохраняются, ответ — «Моё местоположение»
                    await ws.send(json.dumps({"type": "weather-geo", "lat": 55.75,
                                              "lon": 37.62, "enabled": True}))
                    wg = await _wait_kind(ws, "weather")
                    assert wg["ok"] and wg.get("geo") and wg.get("geo_enabled"), wg
                    assert wg["city"] == "Моё местоположение", wg
                    # запрос с geo=true использует сохранённые координаты
                    await ws.send(json.dumps({"type": "weather", "geo": True}))
                    wgeo = await _wait_kind(ws, "weather")
                    assert wgeo["ok"] and wgeo.get("geo"), wgeo
                finally:
                    srv_mod._weather_detail = orig_detail
                print("6. вкладка «Погода»: OK", flush=True)

                # --- 7. «покажи погоду» без города -> сохранённый город -------
                orig_now = srv_mod._weather_now
                seen = {}

                def fake_now(city):
                    seen["city"] = city
                    return {"ok": True, "summary": "Погода: +7 градусов"}

                srv_mod._weather_now = fake_now
                try:
                    await ws.send(json.dumps({"type": "say",
                                              "text": "покажи погоду"}))
                    ex = await _wait_kind(ws, "tool-executed")
                    assert ex["tool"] == "weather" and ex["ok"], ex
                    # В сценарии 6 сохранёлся город «Тестград, Тестания».
                    assert seen.get("city") == "Тестград, Тестания", seen
                    reply = await _wait_kind(ws, "reply")
                    assert "+7" in reply["message"]["text"], \
                        reply["message"]["text"]
                finally:
                    srv_mod._weather_now = orig_now
                print("7. погода без города = мой город: OK", flush=True)

                # --- 8. каталог голосов Piper: формат + ошибка ---------------
                await ws.send(json.dumps({"type": "piper-voices"}))
                cat = await _wait_kind(ws, "piper-voices")
                voices = {v["id"]: v for v in cat.get("voices", [])}
                assert len(voices) == 6, f"ожидалось 6 голосов: {len(voices)}"
                for vid in ("ru_RU-natasha-medium", "ru_RU-dmitri-medium",
                            "es_ES-carlfm-medium", "es_ES-davefx-medium",
                            "en_US-ljspeech-medium", "en_US-joe-medium"):
                    assert vid in voices, f"нет голоса {vid}"
                    assert isinstance(voices[vid]["installed"], bool)
                # Пары мужской/женский на каждый язык — как обещано.
                for lang in ("русский", "испанский", "английский"):
                    pair = [v for v in voices.values() if v["lang"] == lang]
                    genders = sorted(v["gender"] for v in pair)
                    assert genders == ["female", "male"], (lang, genders)
                # Неизвестный голос — честная ошибка, без сети.
                # Сначала приходит started, затем error.
                await ws.send(json.dumps({"type": "piper-download",
                                          "id": "xx-nope"}))
                started = await _wait_kind(ws, "piper-download")
                assert started["state"] == "started", started
                err = await _wait_kind(ws, "piper-download")
                assert err["state"] == "error" and err["id"] == "xx-nope", err
                print("8. каталог голосов Piper: OK", flush=True)

                # --- 9. каталог моделей Vosk: формат + ошибка ----------------
                await ws.send(json.dumps({"type": "vosk-models"}))
                vcat = await _wait_kind(ws, "vosk-models")
                models = {m["id"]: m for m in vcat.get("models", [])}
                assert len(models) == 3, f"ожидалось 3 модели: {len(models)}"
                for mid in ("vosk-model-small-ru-0.22",
                            "vosk-model-small-es-0.42",
                            "vosk-model-small-en-us-0.15"):
                    assert mid in models, f"нет модели {mid}"
                    assert isinstance(models[mid]["installed"], bool)
                # Неизвестная модель — честная ошибка, без сети.
                await ws.send(json.dumps({"type": "vosk-download",
                                          "id": "xx-nope"}))
                v_started = await _wait_kind(ws, "vosk-download")
                assert v_started["state"] == "started", v_started
                v_err = await _wait_kind(ws, "vosk-download")
                assert v_err["state"] == "error" and v_err["id"] == "xx-nope", v_err
                print("9. каталог моделей Vosk: OK", flush=True)

                # --- 10. офлайн-слух: честный исход + wake_extract ---------
                # Исход зависит от окружения: если пакет vosk установлен и
                # модель на месте — сессия стартует (ready); если vosk нет —
                # ядро честно сообщает об ошибке, а не падает. Проверяем
                # фактический исход по наличию vosk, а не предполагаем его.
                import importlib.util
                _vosk_here = importlib.util.find_spec("vosk") is not None
                await ws.send(json.dumps({"type": "offline-start"}))
                oev = await _wait_kind(ws, "offline-ear")
                if _vosk_here:
                    assert oev["event"] == "ready", oev
                    # Глушим сессию, чтобы проверка «бинарный кадр без
                    # сессии» ниже осталась честной.
                    await ws.send(json.dumps({"type": "offline-stop"}))
                    sev = await _wait_kind(ws, "offline-ear")
                    assert sev["event"] == "stopped", sev
                else:
                    assert oev["event"] == "error", oev
                    assert "vosk" in (oev.get("text") or "").lower(), oev
                # Чистая функция извлечения имени — прямо из модуля.
                # VoskSmall не знает редкое «Бастет» и слышит его по-разному;
                # regex ловит семейство (живой зонд Piper→Vosk): баскет,
                # бастер, бастиет, вастет, пастет — но НЕ баскетбол/мастер.
                from core.offline_ears import wake_extract
                assert wake_extract("бастет запиши расход 40") == \
                    (True, "запиши расход 40")
                assert wake_extract("Бастет")[0] is True
                assert wake_extract("привет, как дела") == (False, "")
                for variant in ("баскет", "бастер", "бастиет", "вастет",
                                "пастет", "bastet"):
                    assert wake_extract(variant)[0] is True, variant
                for false_wake in ("баскетбол", "мастер", "мастерская",
                                   "кастет", "паспорт", "раз два три"):
                    assert wake_extract(false_wake)[0] is False, false_wake
                # Бинарный кадр без сессии — не роняет сервер.
                await ws.send(b"\x00\x00" * 64)
                await ws.send(json.dumps({"type": "say", "text": "привет"}))
                reply = await _wait_kind(ws, "reply")
                assert reply.get("message"), reply
                print("10. офлайн-слух: честная ошибка + wake_extract: OK", flush=True)

                # --- 10b. Диалоговое окно: state-машина на фейковом Vosk ---
                import time as _time
                from core.offline_ears import OfflineEarsSession

                class _FakeRec:
                    """Сценарий распознавания: (is_final, текст) на кадр."""
                    def __init__(self, script):
                        self.script = script
                        self.pos = 0

                    def AcceptWaveform(self, chunk):
                        if self.pos < len(self.script):
                            return bool(self.script[self.pos][0])
                        return False

                    def Result(self):
                        item = self.script[self.pos]
                        self.pos += 1
                        return json.dumps({"text": item[1]})

                    def PartialResult(self):
                        return json.dumps({"partial": ""})

                events = []
                cmds = []
                sess = OfflineEarsSession(
                    None, events.append, cmds.append,
                    rec_factory=lambda: _FakeRec([
                        (True, "бастет"), (True, "что там"),
                        (True, "а ещё вопрос")]),
                    command_timeout=0.3, dialog_timeout=0.3)
                sess.start()
                chunk = b"\x01\x02" * 100  # пик > порога тишины

                def _wait(pred, tries=100):
                    for _ in range(tries):
                        if pred():
                            return
                        _time.sleep(0.05)
                    raise AssertionError("condition not reached: "
                                         + repr(events[-5:]) + repr(cmds))

                sess.feed(chunk)  # имя → wake, фаза команды
                _wait(lambda: any(e.get("event") == "wake" for e in events))
                sess.feed(chunk)  # команда без имени
                _wait(lambda: len(cmds) == 1)
                assert cmds[0] == "что там", cmds
                sess.open_dialogue()  # окно после ответа
                _wait(lambda: any(e.get("event") == "dialog_open"
                                  for e in events))
                sess.feed(chunk)  # следующий вопрос — без имени, в окне
                _wait(lambda: len(cmds) == 2)
                assert cmds[1] == "а ещё вопрос", cmds
                sess.open_dialogue()  # окно, в которое никто не говорит
                _wait(lambda: any(e.get("event") == "dialog_timeout"
                                  for e in events))
                sess.stop()
                print("10b. Диалоговое окно: state-машина: OK", flush=True)

                # --- 10d. Partial-wake + guard'ы команды ---------------------
                # Имя в ПРОМЕЖУТОЧНОМ результате будит сразу; в фазе команды
                # голое имя и одиночный обрывок НЕ доставляются в мозг.
                class _FakeRec2:
                    """Сценарий на кадр: ('final'|'partial', текст)."""
                    def __init__(self, script):
                        self.script = script
                        self.pos = 0

                    def AcceptWaveform(self, chunk):
                        if (self.pos < len(self.script)
                                and self.script[self.pos][0] == "final"):
                            self.pos += 1
                            return True
                        return False

                    def Result(self):
                        return json.dumps(
                            {"text": self.script[self.pos - 1][1]})

                    def PartialResult(self):
                        if (self.pos < len(self.script)
                                and self.script[self.pos][0] == "partial"):
                            text = self.script[self.pos][1]
                            self.pos += 1
                            return json.dumps({"partial": text})
                        return json.dumps({"partial": ""})

                events4 = []
                cmds4 = []
                sess4 = OfflineEarsSession(
                    None, events4.append, cmds4.append,
                    rec_factory=lambda: _FakeRec2([
                        ("partial", "бастет"),   # partial-wake (idle)
                        ("final", "бастет"),     # имя-в-команде → не доставляется
                        ("final", "шум"),        # одиночный обрывок → не доставляется
                        ("final", "какая погода"),  # 2 слова → доставляется
                    ]),
                    command_timeout=5.0, dialog_timeout=5.0)
                sess4.start()
                chunk4 = b"\x01\x02" * 100

                def _wait4(pred, tries=100):
                    for _ in range(tries):
                        if pred():
                            return
                        _time.sleep(0.05)
                    raise AssertionError("10d condition not reached: "
                                         + repr(events4[-5:]) + repr(cmds4))

                sess4.feed(chunk4)  # partial «бастет» → мгновенный wake
                _wait4(lambda: any(e.get("event") == "wake"
                                   and e.get("partial") for e in events4))
                sess4.feed(chunk4)  # финал — только имя: ждём вопрос, не команда
                sess4.feed(chunk4)  # одиночный обрывок «шум»: не команда
                _time.sleep(0.3)
                assert not cmds4, f"мусор доставлен в мозг: {cmds4}"
                sess4.feed(chunk4)  # «какая погода» — настоящая команда
                _wait4(lambda: len(cmds4) == 1)
                assert cmds4[0] == "какая погода", cmds4
                sess4.stop()
                print("10d. Partial-wake + guard'ы команды: OK", flush=True)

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