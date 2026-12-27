"""Офлайн-слух (Vosk): микрофон браузера → PCM-кадры → Vosk → wake-word и команды.

Архитектура (своя реализация: слух живёт в Python-ядре, браузер — только
источник звука):
- браузер захватывает микрофон через AudioWorklet (ui/pcm-worklet.js) и шлёт
  кадры PCM 16 бит, моно, 16 кГц бинарными кадрами WebSocket;
- сервер кормит ими Vosk (модель грузится один раз на сервер и шарится
  между соединениями);
- энергетический гейт не даёт распознавателю чистую тишину (экономия CPU);
- конец фразы = endpoint Vosk (AcceptWaveform=True);
- state-машина: idle (ждём имя «Бастет») → command (ждём команду, таймаут
  10 с продлевается, пока слышна речь) → idle; команда уходит в обычный
  диалоговый конвейер (handle_user_text, source="voice") — те же пути,
  что и у голосовых сообщений.

Пакет vosk есть только в серверном Python (3.11/3.12); импорт ленивый,
отсутствующий пакет возвращается честной ошибкой.
"""

from __future__ import annotations

import array
import json
import queue
import re
import threading
import time

# Имя может быть записано распознавалкой с ошибками («бастед», «баcтет»
# с латинской c) — ловим мягким regex, как в браузерном wake-word.
WAKE_RE = re.compile(r"(б[аб]с[тд][её][тд]|b[as][sc][te][eh][th])", re.IGNORECASE)
SILENCE_PEAK = 400          # пик |Int16|; ниже — тишина, не кормим Vosk
COMMAND_TIMEOUT_SEC = 10.0  # ждём команду после одного имени
DIALOG_TIMEOUT_SEC = 30.0   # диалоговое окно после ответа (как у Siri:
                            # 5–8 с у Google/Alexa — мало для разговора,
                            # 30–60 с — открытое окно; настраивается)
QUEUE_LIMIT = 200           # защита от раздувания очереди при отставании

_TICK = object()
_STOP = object()

# Слова для сравнения «услышанное vs читаемый ответ» (эхо-фильтр) и
# команды остановки озвучки.
_SPEECH_WORD_RE = re.compile(r"[а-яa-zё0-9]{3,}")
STOP_RE = re.compile(r"\b(стоп|хватит|молчи|замолчи|тише|достаточно)\b",
                     re.IGNORECASE)


def _speech_words(text: str) -> set:
    """Значимые слова фразы (короче 3 символов отбрасываем — шум)."""
    return set(_SPEECH_WORD_RE.findall((text or "").lower()))


def vosk_available() -> tuple[bool, str]:
    """Есть ли пакет vosk в этом Python. Честный ответ, без магии."""
    try:
        import vosk  # noqa: F401
        return True, ""
    except ImportError:
        return False, ("Пакет vosk не установлен в серверном Python "
                       "(нужен 3.11/3.12) — офлайн-слух здесь недоступен; "
                       "браузерный Web Speech работает как раньше.")


def load_vosk_model(model_dir: str):
    """Загрузить модель Vosk (секунды, ~300 МБ RAM). Вызывать в потоке."""
    from vosk import Model
    return Model(model_dir)


def wake_extract(text: str) -> tuple[bool, str]:
    """(есть ли имя, текст после имени). Пустое имя после «Бастет» — ок."""
    m = WAKE_RE.search(text or "")
    if not m:
        return False, ""
    after = (text or "")[m.end():].strip(" ,!.:;—–-\t")
    return True, after


def _chunk_peak(chunk: bytes) -> int:
    """Пик Int16-кадра (каждое 4-е значение — скорость важнее точности)."""
    if len(chunk) < 2:
        return 0
    a = array.array("h")
    a.frombytes(chunk[: len(chunk) - (len(chunk) % 2)])
    peak = 0
    for v in a[::4]:
        av = -v if v < 0 else v
        if av > peak:
            peak = av
    return peak


class OfflineEarsSession:
    """Одно стриминговое соединение: PCM-вход → Vosk → события наружу.

    emit(payload) вызывается из рабочего потока — вызывающий обязан сам
    запланировать это в event loop (см. handle_ws). on_command(text) —
    то же; доставляет команду в диалог.
    """

    def __init__(self, model, emit, on_command, rec_factory=None,
                 command_timeout: float = COMMAND_TIMEOUT_SEC,
                 dialog_timeout: float = DIALOG_TIMEOUT_SEC) -> None:
        self._model = model
        self._emit = emit
        self._on_command = on_command
        self._rec_factory = rec_factory
        self._command_timeout = float(command_timeout)
        self._dialog_timeout = float(dialog_timeout)
        self._queue: queue.Queue = queue.Queue()
        self._rec = None
        # idle (ждём имя) → command (после одного имени ждём команду)
        # → dialogue (после ответа ждём следующий вопрос без имени).
        self._state = "idle"
        self._deadline = 0.0
        self._in_speech = False
        self._stopped = False
        self._thread: threading.Thread | None = None
        # Фаза «Бастет говорит ответом»: клиент включил озвучку. Слушаем,
        # но речью владельца считаем только перебивание (эхо-фильтр ниже).
        self._speaking = False
        self._spoken_words: set = set()

    def start(self) -> None:
        if self._rec_factory is not None:
            self._rec = self._rec_factory()
        else:
            from vosk import KaldiRecognizer
            self._rec = KaldiRecognizer(self._model, 16000)
        self._thread = threading.Thread(target=self._run, daemon=True,
                                        name="offline-ears")
        self._thread.start()

    def open_dialogue(self) -> None:
        """Открыть диалоговое окно: вызывается, когда клиент закончил
        произносить ответ — дальше свободная речь = следующий вопрос."""
        if self._stopped:
            return
        self._state = "dialogue"
        self._deadline = time.time() + self._dialog_timeout
        self._emit({"type": "offline-ear", "event": "dialog_open",
                    "seconds": int(self._dialog_timeout)})

    def set_speaking(self, spoken_text: str = "") -> None:
        """Клиент начал озвучивать ответ: фаза перебивания.

        Стриминг звука НЕ глушим (браузерное эхоподавление работает), но
        фраза владельца отличается от читаемого текста — это перебивание,
        а не эхо собственного голоса.
        """
        self._speaking = True
        self._spoken_words = _speech_words(spoken_text)

    def clear_speaking(self) -> None:
        """Озвучка закончилась (или остановлена перебиванием)."""
        self._speaking = False
        self._spoken_words = set()

    def feed(self, pcm: bytes) -> None:
        if not self._stopped and self._rec is not None:
            if self._queue.qsize() < QUEUE_LIMIT:
                self._queue.put(pcm)

    def stop(self) -> None:
        self._stopped = True
        self._queue.put(_STOP)

    # --- рабочий поток -------------------------------------------------
    def _run(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=0.5)
            except queue.Empty:
                item = _TICK
            if item is _STOP:
                break
            if item is not _TICK:
                self._process_audio(item)
            if (self._state in ("command", "dialogue")
                    and time.time() > self._deadline):
                was_dialogue = self._state == "dialogue"
                self._state = "idle"
                self._emit({"type": "offline-ear",
                            "event": "dialog_timeout" if was_dialogue
                            else "timeout"})

    def _process_audio(self, chunk: bytes) -> None:
        if not self._in_speech:
            if _chunk_peak(chunk) < SILENCE_PEAK:
                return  # чистая тишина — не тратим CPU распознавателя
            self._in_speech = True
        try:
            is_final = self._rec.AcceptWaveform(chunk)
        except Exception:  # noqa: BLE001 — битый кадр не убивает сессию
            return
        if is_final:
            self._in_speech = False
            text = ""
            try:
                text = json.loads(self._rec.Result() or "{}").get("text", "").strip()
            except ValueError:
                pass
            if text:
                if self._speaking:
                    self._handle_speaking_utterance(text)
                else:
                    self._handle_utterance(text)
            return
        if self._speaking:
            # Пока читаем ответ — промежуточные не показываем (это в основном
            # эхо собственного голоса), ждём конец фразы = перебивание.
            return
        try:
            partial = json.loads(self._rec.PartialResult() or "{}").get("partial", "")
        except ValueError:
            partial = ""
        if partial:
            if self._state == "command":
                # Владелец ещё говорит — не роняем таймаут команды.
                self._deadline = time.time() + self._command_timeout
            elif self._state == "dialogue":
                # Говорит в диалоговом окне — продлеваем его.
                self._deadline = time.time() + self._dialog_timeout
            self._emit({"type": "offline-ear", "event": "partial",
                        "text": partial})

    def _handle_utterance(self, text: str) -> None:
        is_wake, after = wake_extract(text)
        if self._state == "idle":
            if not is_wake:
                # Фоновая речь без имени — не беспокоим владельца.
                self._emit({"type": "offline-ear", "event": "ignored",
                            "text": text})
                return
            self._emit({"type": "offline-ear", "event": "wake",
                        "text": text})
            if len(after) >= 2:
                self._deliver(after)
            else:
                self._state = "command"
                self._deadline = time.time() + self._command_timeout
        elif self._state == "command":
            self._state = "idle"
            self._deliver(text)
        else:  # dialogue — следующий вопрос без имени
            # Имя внутри окна допустимо («Бастет, а ещё…») — отправляем
            # фразу после имени; без имени — фразу целиком.
            if is_wake and len(after) >= 2:
                self._deliver(after)
            else:
                self._deliver(text)
            # Новое окно откроется, когда клиент доскажет ответ
            # (offline-dialog-open), — иначе не «зовём» её дважды.
            self._state = "idle"

    def _handle_speaking_utterance(self, text: str) -> None:
        """Фраза, услышанная ПОКА Бастет говорит ответом.

        Три исхода: это эхо её собственного голоса (совпала со словами
        читаемого ответа) — игнор; «стоп/хватит/молчи» — остановить
        озвучку; иначе — перебивание: остановить её и обработать фразу
        как новую команду (с именем или без).
        """
        words = _speech_words(text)
        is_wake, after = wake_extract(text)
        # Короткие обрывки (<3 значимых слов) без stop/wake — эхо/шум.
        if len(words) < 3 and not (STOP_RE.search(text) or is_wake):
            return
        if len(words) >= 3 and self._spoken_words:
            overlap = len(words & self._spoken_words) / len(words)
            if overlap >= 0.6:
                # Почти те же слова, что сейчас читаются вслух — это она сама.
                self._emit({"type": "offline-ear", "event": "echo",
                            "text": text})
                return
        if STOP_RE.search(text) and not is_wake:
            # «Стоп» — просто замолчать, командой не считаем.
            self._speaking = False
            self._state = "idle"
            self._emit({"type": "offline-ear", "event": "barge",
                        "kind": "stop", "text": text})
            return
        self._speaking = False
        self._emit({"type": "offline-ear", "event": "barge",
                    "kind": "speech", "text": text})
        if is_wake and len(after) >= 2:
            self._deliver(after)
        elif not is_wake:
            self._deliver(text)
        else:
            self._state = "command"
            self._deadline = time.time() + self._command_timeout

    def _deliver(self, text: str) -> None:
        self._emit({"type": "offline-ear", "event": "command", "text": text})
        self._on_command(text)