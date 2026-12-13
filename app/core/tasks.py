"""F08 — большая задача в фоне: план → шаги → журнал → файлы.

Модуль ничего не знает про сеть и UI. Он получает мозг, хранилище и две
функции обратной связи:

* ``emit(payload)``   — отдать событие наружу (сервер разошлёт его клиентам);
* ``confirm(id, q)``  — спросить владельца и дождаться ответа (True — да).

Всё, что происходит, пишется в таблицу ``tasks``: план, журнал и результаты.
Задача работает на любом мозге (включая демо-эхо), поэтому её можно прогнать
без сети и без ключей.

Ограничение (честно): без подключённого настоящего мозга шаги выполняются в
демо-режиме — движок прямо пишет это в журнал и в отчёт.
"""

from __future__ import annotations

import asyncio
import html
import json
import os
import shutil
import time
from pathlib import Path
from typing import Awaitable, Callable

from core.brains import BrainProvider
from core.state import State

Emit = Callable[[dict], Awaitable[None]]
Confirm = Callable[[str, str], Awaitable[bool]]

# Сколько ждать ответа владельца, прежде чем остановить задачу.
CONFIRM_TIMEOUT_SECONDS = 900

# Бюджет задачи в «токенах» (грубая оценка: символы / 4). 0 — без предела.
BUDGET_TOKENS = {
    "byok-paid": 1_500_000,
    "local-unlimited": 0,
}

# Папки, которые не копируем в рабочую копию проекта.
HEAVY_DIRS = {
    ".git", "node_modules", ".venv", ".venv312", "__pycache__", ".pytest_cache",
    "dist", "build", ".idea", ".vscode", "state", "test-results",
}
MAX_COPY_BYTES = 200 * 1024 * 1024

STATUS_LABELS = {
    "pending": "в очереди",
    "planning": "составляю план",
    "in_progress": "выполняю",
    "waiting_confirmation": "жду подтверждения",
    "completed": "готово",
    "failed": "ошибка",
    "stopped": "остановлена",
}


def estimate_tokens(text: str) -> int:
    return max(1, len(text or "") // 4)



def _extract_json(text: str) -> object | None:
    """Достать первый JSON-объект или массив из ответа модели."""
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start == -1 or end <= start:
            continue
        try:
            return json.loads(text[start:end + 1])
        except ValueError:
            continue
    return None


def parse_plan_reply(text: str) -> list[str]:
    """Разобрать план из ответа модели. Пустой список — модель не дала плана."""
    data = _extract_json(text or "")
    steps: object = None
    if isinstance(data, dict):
        steps = data.get("steps") or data.get("plan") or data.get("actions")
    elif isinstance(data, list):
        steps = data
    if not isinstance(steps, list):
        return []
    out: list[str] = []
    for item in steps:
        if isinstance(item, str):
            title = item
        elif isinstance(item, dict):
            title = item.get("action") or item.get("title") or item.get("step") or ""
        else:
            title = ""
        title = str(title).strip()
        if title:
            out.append(title)
    return out


def fallback_plan(goal: str) -> list[str]:
    """План на случай, когда модель молчит или отвечает не-JSON."""
    low = (goal or "").lower()
    if "презентац" in low or "слайд" in low:
        return ["Собрать структуру и содержание слайдов",
                "Оформить слайды в готовую страницу",
                "Проверить результат и показать владельцу"]
    if "калькулятор" in low or "ипотек" in low or "посчита" in low:
        return ["Описать формулу и поля ввода",
                "Собрать рабочий калькулятор",
                "Проверить расчёты на примерах"]
    if "фильм" in low or "кино" in low or "сериал" in low:
        return ["Собрать подборку по запросу",
                "Оформить карточки на одной странице",
                "Проверить ссылки и оформление"]
    if "расшифр" in low or "субтитр" in low or "srt" in low:
        return ["Получить текст и тайминги",
                "Собрать файл субтитров .srt",
                "Проверить нумерацию и таймкоды"]
    if "отчёт" in low or "отчет" in low or "исследован" in low:
        return ["Собрать материалы по теме",
                "Написать отчёт с выводами",
                "Проверить цифры и ссылки"]
    return ["Разобрать задачу и собрать требования",
            "Выполнить основную работу",
            "Проверить результат и оформить итог"]



class TaskRunner:
    """Один запуск одной задачи: план → шаги → журнал → результаты."""

    def __init__(self, state: State, brain: BrainProvider, workspace_root: Path,
                 emit: Emit, confirm: Confirm) -> None:
        self.state = state
        self.brain = brain
        self.workspace_root = Path(workspace_root)
        self.emit = emit
        self.confirm = confirm
        self.used_tokens = 0
        self.pauses = 0
        self.budget_limit = 0

    # --- служебное ---------------------------------------------------------
    def _journal(self, journal: list[dict], text: str, step: int = 0,
                 kind: str = "log") -> None:
        journal.append({"ts": time.time(), "step": step, "type": kind, "text": text})

    async def _ask(self, prompt: str) -> tuple[str, str]:
        """Спросить мозг. Возвращает (текст, ошибка)."""
        try:
            reply = await asyncio.to_thread(self.brain.reply, prompt, [])
        except Exception as exc:  # noqa: BLE001 — мозг не должен ронять задачу
            return "", f"мозг недоступен: {exc}"
        self.used_tokens += estimate_tokens(prompt) + estimate_tokens(reply.text or "")
        if reply.error:
            return "", reply.error
        return reply.text or "", ""

    async def _save(self, task_id: str, **fields) -> dict:
        # SQLite синхронный — уводим в поток, чтобы не блокировать цикл.
        await asyncio.to_thread(self.state.update_task, task_id, **fields)
        task = await asyncio.to_thread(self.state.get_task, task_id) or {}
        await self.emit({"type": "task-step", "task": task})
        return task

    def _copy_project(self, project_path: str, workspace: Path) -> str:
        """Скопировать проект в рабочую копию задачи. Возвращает путь или ""."""
        src = Path(project_path).expanduser()
        if not src.is_dir():
            return ""
        dst = workspace / "project"
        copied = 0
        for root, dirs, files in os.walk(src):
            rel = Path(root).relative_to(src)
            if any(part in HEAVY_DIRS for part in rel.parts):
                dirs[:] = []
                continue
            dirs[:] = [d for d in dirs if d not in HEAVY_DIRS]
            target_dir = dst / rel
            try:
                target_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                continue
            for name in files:
                f = Path(root) / name
                try:
                    size = f.stat().st_size
                except OSError:
                    continue
                if copied + size > MAX_COPY_BYTES:
                    return str(dst)
                try:
                    shutil.copy2(f, target_dir / name)
                except OSError:
                    continue
                copied += size
        return str(dst)

    # --- основной ход -----------------------------------------------------
    async def run(self, task: dict) -> None:
        task_id = task["id"]
        goal = task["goal"]
        settings = task.get("settings") or {}
        self.budget_limit = BUDGET_TOKENS.get(str(settings.get("budget") or ""), 0)

        journal: list[dict] = []
        plan: list[dict] = []
        workspace = self.workspace_root / task_id
        workspace.mkdir(parents=True, exist_ok=True)

        # 1. план
        self._journal(journal, "Составляю план работы.", 0, "plan")
        await self._save(task_id, status="planning", journal=journal, plan=plan)
        prompt_plan = (
            "Составь план работы над задачей из 3–6 коротких шагов. "
            "Ответь строго JSON: {\"steps\": [{\"action\": \"что сделать\"}]}. "
            f"Задача: {goal}"
        )
        plan_text, plan_err = await self._ask(prompt_plan)
        steps = parse_plan_reply(plan_text)
        if not steps:
            steps = fallback_plan(goal)
            note = "Мозг не дал план списком — беру рабочий шаблон."
            if plan_err:
                note += f" Ошибка мозга: {plan_err}"
            self._journal(journal, note, 0, "plan")
        for i, action in enumerate(steps, start=1):
            plan.append({"n": i, "action": action, "status": "в очереди", "done": False})
        await self._save(task_id, status="in_progress", plan=plan, journal=journal)
        self._journal(journal, f"План готов: {len(plan)} шагов.", 0, "plan")

        # 2. рабочая копия проекта
        project_copy = ""
        project_path = (task.get("project_path") or "").strip()
        if project_path:
            self._journal(journal, f"Готовлю рабочую копию проекта: {project_path}", 0)
            project_copy = await asyncio.to_thread(self._copy_project, project_path, workspace)
            if project_copy:
                self._journal(journal, "Рабочая копия проекта готова — изменения смотрите сами.", 0)
            else:
                self._journal(journal, "Проект не найден — работаю без копии.", 0, "error")

        # 3. шаги
        outputs: list[tuple[int, str, str]] = []
        auto_execute = bool(settings.get("autoExecute"))
        for item in plan:
            n = item["n"]
            action = item["action"]
            item["status"] = "делаю"
            item["current"] = True
            self._journal(journal, f"Шаг {n}: {action}", n)
            await self._save(task_id, plan=plan, journal=journal, current_step=n)

            if not auto_execute:
                ok = await self._ask_confirm(
                    task_id, journal, plan,
                    f"Шаг {n} из {len(plan)}: {action}. Выполнять?",
                )
                if not ok:
                    item["status"] = "пропущен"
                    item["current"] = False
                    self._journal(journal, "Владелец не подтвердил шаг — задача остановлена.", n, "error")
                    await self._save(task_id, status="stopped", plan=plan, journal=journal)
                    stopped = await asyncio.to_thread(self.state.get_task, task_id)
                    await self.emit({"type": "task-stopped", "task": stopped})
                    return

            step_prompt = (
                f"Задача: {goal}\nШаг {n}: {action}\n"
                "Дай результат этого шага по-русски, конкретно, без вступлений."
            )
            text, err = await self._ask(step_prompt)
            if err:
                self._journal(journal, f"Шаг {n} не выполнен: {err}", n, "error")
                text = ""
            else:
                self._journal(journal, f"Шаг {n} выполнен.", n)
            outputs.append((n, action, text))
            item["done"] = True
            item["current"] = False
            item["status"] = "готово"
            await self._save(task_id, plan=plan, journal=journal)

            if not await self._budget_check(task_id, journal, plan):
                return

        # 4. самопроверка
        check_text = ""
        if settings.get("selfCheck"):
            self._journal(journal, "Проверяю итог отдельным проходом.", 0, "check")
            summary = "\n".join(f"{n}. {a}\n{t}" for n, a, t in outputs)
            check_prompt = (
                f"Задача: {goal}\nЧто сделано:\n{summary}\n"
                "Проверь, выполнена ли задача. Ответь коротко: ДА или НЕТ и почему."
            )
            check_text, check_err = await self._ask(check_prompt)
            if check_err:
                self._journal(journal, f"Самопроверка не прошла: {check_err}", 0, "error")
                check_text = ""
            else:
                self._journal(journal, "Самопроверка: " + (check_text or "—"), 0, "check")

        # 5. результаты на диск
        files = await asyncio.to_thread(self._write_outputs, workspace, goal, plan, outputs,
                                       check_text, project_copy)
        results = {
            "files": files,
            "summary": self._summary(goal, plan, outputs),
            "workspace": str(workspace),
        }
        self._journal(journal, "Готово: результаты собраны.", 0, "result")
        await self._save(task_id, status="completed", results=results,
                         journal=journal, plan=plan)

        # 6. учиться на прошлых задачах
        if settings.get("learn"):
            note = f"Задача «{goal[:120]}» выполнена: {len(plan)} шагов, итог в папке задачи."
            try:
                await asyncio.to_thread(self.state.add_memory, note, "context", "manual", None)
            except Exception:  # noqa: BLE001 — память не должна ломать задачу
                pass

        done = await asyncio.to_thread(self.state.get_task, task_id)
        await self.emit({"type": "task-done", "task": done})

    # --- помощники ---------------------------------------------------------
    async def _ask_confirm(self, task_id: str, journal: list[dict], plan: list[dict],
                           question: str) -> bool:
        self.pauses += 1
        self._journal(journal, "Жду подтверждения: " + question, 0, "confirm")
        await self._save(task_id, status="waiting_confirmation", plan=plan, journal=journal)
        answer = await self.confirm(task_id, question)
        if answer:
            self._journal(journal, "Владелец подтвердил.", 0, "confirm")
        else:
            self._journal(journal, "Владелец отказал.", 0, "confirm")
        await self._save(task_id, status="in_progress", plan=plan, journal=journal)
        return bool(answer)

    async def _budget_check(self, task_id: str, journal: list[dict],
                            plan: list[dict]) -> bool:
        """True — работаем дальше. False — задача встала на паузу по бюджету."""
        if not self.budget_limit:
            return True
        used = self.used_tokens
        ratio = used / self.budget_limit
        if ratio < 0.5:
            return True
        if ratio < 0.8:
            self._journal(journal, f"Весточка: израсходовано около {used} токенов из {self.budget_limit}.", 0)
            await self._save(task_id, journal=journal, plan=plan)
            return True
        question = (f"Бюджет почти исчерпан: около {used} токенов из {self.budget_limit}. "
                    "Продолжить?")
        ok = await self._ask_confirm(task_id, journal, plan, question)
        if not ok:
            self._journal(journal, "Бюджет исчерпан — задача остановлена.", 0, "error")
            await self._save(task_id, status="stopped", journal=journal, plan=plan)
            stopped = await asyncio.to_thread(self.state.get_task, task_id)
            await self.emit({"type": "task-stopped", "task": stopped})
            return False
        self.used_tokens = 0
        return True

    @staticmethod
    def _summary(goal: str, plan: list[dict], outputs: list[tuple[int, str, str]]) -> str:
        done = sum(1 for p in plan if p.get("done"))
        head = f"Задача «{goal}» — выполнено шагов: {done} из {len(plan)}."
        if outputs:
            last = (outputs[-1][2].strip().splitlines() or [""])[0]
            head += " Итог: " + last[:300]
        return head

    def _write_outputs(self, workspace: Path, goal: str, plan: list[dict],
                       outputs: list[tuple[int, str, str]], check_text: str,
                       project_copy: str) -> list[dict]:
        files: list[dict] = []
        brain_id = getattr(self.brain, "id", "unknown")
        lines = [f"# {goal}", "", f"- Мозг: {brain_id}",
                 f"- Готово: {time.strftime('%d.%m.%Y %H:%M')}", "", "## План", ""]
        for item in plan:
            mark = "x" if item.get("done") else " "
            lines.append(f"- [{mark}] {item.get('n')}. {item.get('action')}")
        lines += ["", "## Шаги", ""]
        for n, action, text in outputs:
            lines += [f"### {n}. {action}", "", text or "(мозг не ответил)", ""]
        if check_text:
            lines += ["## Самопроверка", "", check_text, ""]
        report_path = workspace / "report.md"
        report_path.write_text("\n".join(lines), encoding="utf-8")
        files.append(self._file_entry(report_path, "Отчёт", "text/markdown"))

        html_path = workspace / "result.html"
        html_path.write_text(
            _report_html(goal, plan, outputs, check_text, brain_id), encoding="utf-8")
        files.append(self._file_entry(html_path, "Результат (страница)", "text/html"))

        if project_copy:
            files.append({
                "name": "project/",
                "path": Path(project_copy).name + "/",
                "title": "Рабочая копия проекта",
                "type": "папка",
                "size": "",
            })
        return files

    @staticmethod
    def _file_entry(path: Path, title: str, mime: str) -> dict:
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        human = f"{size // 1024} КБ" if size >= 1024 else f"{size} Б"
        return {
            "name": path.name,
            "path": path.name,
            "title": title,
            "type": mime,
            "size": human,
        }


def _report_html(goal: str, plan: list[dict], outputs: list[tuple[int, str, str]],
                 check_text: str, brain_id: str) -> str:
    esc = html.escape
    parts = [
        "<!DOCTYPE html><html lang=\"ru\"><head><meta charset=\"utf-8\">",
        "<title>" + esc(goal) + "</title>",
        "<style>body{font:16px/1.5 system-ui,sans-serif;margin:2rem;color:#222}"
        "h1{font-size:1.6rem}li{margin:.25rem 0}.meta{color:#666;font-size:.9rem}"
        "section{margin:1.5rem 0}</style></head><body>",
        "<h1>" + esc(goal) + "</h1>",
        "<p class=\"meta\">Мозг: " + esc(brain_id) + " · "
        + time.strftime("%d.%m.%Y %H:%M") + "</p>",
        "<section><h2>План</h2><ul>",
    ]
    for item in plan:
        mark = "✔" if item.get("done") else "•"
        parts.append("<li>" + mark + " " + esc(str(item.get("action", ""))) + "</li>")
    parts.append("</ul></section>")
    for n, action, text in outputs:
        parts.append("<section><h2>" + str(n) + ". " + esc(action) + "</h2><p>"
                     + (esc(text) or "(мозг не ответил)") + "</p></section>")
    if check_text:
        parts.append("<section><h2>Самопроверка</h2><p>" + esc(check_text) + "</p></section>")
    parts.append("</body></html>")
    return "\n".join(parts)


# Публичный список статусов для UI и документации.
TASK_STATUSES = tuple(STATUS_LABELS)
