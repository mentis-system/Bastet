#!/usr/bin/env python3
"""Brand sweep — блокировка следов чужого продукта в коммерческом репозитории.

Три независимых правила:

  1. Точные маркеры из приватного denylist. Список лежит ВНЕ репозитория
     (файл `replica/_sources-private.md` в банке памяти) и читается оттуда.
     В самом репозитории запрещённых строк нет — иначе guard сам стал бы
     источником утечки.
  2. Внешние ссылки: только хосты из allowlist. Любая новая ссылка наружу
     требует явного решения владельца — так в репозиторий не попадёт ссылка
     на проприетарный материал, даже если её забыли внести в denylist.
  3. Бинарные ассеты: только в разрешённых папках. Свои иконки/аватары
     добавляются осознанно, расширением allowlist.

Запуск:
    python replica/brand_sweep.py            # staged-файлы (так вызывает хук)
    python replica/brand_sweep.py --all      # все файлы рабочего дерева
    python replica/brand_sweep.py --history  # все объекты всех коммитов
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ── правило 2: allowlist внешних хостов ──────────────────────────────────────
ALLOWED_HOSTS = {
    "127.0.0.1", "localhost", "0.0.0.0", "[::1]",
    "api.openai.com", "api.deepseek.com", "api.groq.com", "api.mistral.ai",
    "api.anthropic.com", "generativelanguage.googleapis.com",
    "ajax.googleapis.com",
    "openrouter.ai", "api.together.xyz", "api.fireworks.ai",
    # Nvidia NIM — бесплатный доступ к моделям (пресет по запросу, 27.12.2026).
    "integrate.api.nvidia.com",
    "registry.npmjs.org", "pypi.org", "files.pythonhosted.org",
    "www.w3.org", "w3.org",
    # «Руки» релиза 1: бесплатные умения без ключей — погода (wttr.in)
    # и запасной поиск (DuckDuckGo HTML + Instant Answer API); основной поиск — свой SearXNG.
    "wttr.in", "html.duckduckgo.com", "api.duckduckgo.com",
    # Голоса Piper «по кнопке»: открытый датасет rhasspy/piper-voices.
    "huggingface.co",
    # Модели Vosk «по кнопке»: официальный сайт Vosk (Apache 2.0).
    "alphacephei.com",
}
# на github.com допускаются только свои репозитории и репозиторий методологии
ALLOWED_GITHUB_PATHS = ("mentis-system/", "Jakeschincariol/replica-skill")

# ── правило 3: разрешённые папки для бинарных файлов ────────────────────────
# app/ui/icons/ — собственные иконки приложения, рисуются нашим скриптом
# tools/make_icons.py по палитре replica/design/tokens.css (чистая комната).
ALLOWED_BINARY_DIRS = ("replica/clone-screens/", "app/ui/icons/")
BINARY_EXTS = {
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg",
    ".woff", ".woff2", ".ttf", ".otf", ".eot",
    ".mp3", ".wav", ".ogg", ".m4a", ".flac",
    ".mp4", ".webm", ".mov", ".avi",
    ".pdf", ".zip", ".7z", ".rar", ".exe", ".msi", ".dmg", ".pkg", ".deb", ".bin",
}
TEXT_EXTS = {
    ".py", ".js", ".mjs", ".cjs", ".ts", ".html", ".css", ".md", ".json", ".csv",
    ".txt", ".yml", ".yaml", ".toml", ".cfg", ".ini", ".sql", ".ps1", ".sh",
    ".gitignore", ".gitattributes", ".clinerules",
}
SKIP_DIRS = {
    ".git", "node_modules", ".venv", ".venv312", ".tools", "__pycache__",
    "state", "test-results", "playwright-report", ".pytest_cache",
    "app/ui/assets",
}

URL_RE = re.compile(r"https?://[^\s\"'<>)\]]+")
DEFAULT_DENYLIST_LOCATIONS = (
    r"C:\Users\olekm\Bastet_Bisnes\replica\_sources-private.md",
    "~/replica/_sources-private.md",
)


def load_denylist() -> list[str]:
    """Читает приватный denylist. Нет файла — правило 1 просто не работает."""
    candidates: list[Path] = []
    env = os.environ.get("BASTET_DENYLIST")
    if env:
        candidates.append(Path(env))
    for raw in DEFAULT_DENYLIST_LOCATIONS:
        candidates.append(Path(os.path.expandvars(os.path.expanduser(raw))))

    for path in candidates:
        try:
            if not path.is_file():
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "## DENYLIST" not in text:
            continue
        # читаем ТОЛЬКО fenced-блок под заголовком: иначе в список попадут
        # строки обычного текста и markdown-разделители таблиц
        tail = text.split("## DENYLIST", 1)[1]
        lines = tail.splitlines()
        tokens: list[str] = []
        inside = False
        for line in lines:
            stripped = line.strip()
            if stripped.startswith("```"):
                if inside:
                    break
                inside = True
                continue
            if not inside:
                continue
            if not stripped or stripped.startswith("#"):
                continue
            tokens.append(stripped)
        if tokens:
            return sorted(set(tokens), key=len, reverse=True)
    return []


def is_text_file(path: Path) -> bool:
    if path.suffix.lower() in TEXT_EXTS:
        return True
    try:
        with path.open("rb") as fh:
            return b"\x00" not in fh.read(4096)
    except OSError:
        return False


def scan_text(name: str, text: str, denylist: list[str]) -> list[str]:
    problems: list[str] = []
    lower = text.lower()

    for token in denylist:
        if token.lower() in lower:
            for num, line in enumerate(text.splitlines(), 1):
                if token.lower() in line.lower():
                    problems.append(
                        f"{name}:{num}: запрещённый маркер из denylist -> {line.strip()[:120]}")
                    break

    for match in URL_RE.finditer(text):
        url = match.group(0)
        host = url.split("://", 1)[1].split("/", 1)[0].split("?", 1)[0]
        host = host.rsplit("@", 1)[-1].split(":", 1)[0].strip("[]").lower()
        if not host:
            continue
        # плейсхолдеры в документации ({HOST}, …, api…/v1) — не реальные адреса
        if not re.fullmatch(r"[a-z0-9.-]+", host):
            continue
        if host in ALLOWED_HOSTS:
            continue
        if host == "github.com":
            rest = url.split("://", 1)[1]
            path_part = rest.split("/", 1)[1] if "/" in rest else ""
            if path_part.startswith(ALLOWED_GITHUB_PATHS):
                continue
        problems.append(f"{name}: внешняя ссылка на неразрешённый хост -> {url[:120]}")
    return problems



def check_binary(name: str) -> list[str] | None:
    ext = Path(name).suffix.lower()
    if ext not in BINARY_EXTS:
        return None
    rel = name.replace("\\", "/")
    if any(rel.startswith(prefix) for prefix in ALLOWED_BINARY_DIRS):
        return None
    return [f"{name}: бинарный/ассетный файл вне разрешённых папок "
            f"({', '.join(ALLOWED_BINARY_DIRS)})"]


def iter_working_files() -> list[str]:
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            out.append(str(Path(dirpath, name).relative_to(ROOT)).replace("\\", "/"))
    return sorted(out)


def iter_staged_files() -> list[str]:
    res = subprocess.run(["git", "-C", str(ROOT), "diff", "--cached", "--name-only",
                          "--diff-filter=ACMR"], capture_output=True, text=True, check=False)
    return sorted(line.strip() for line in res.stdout.splitlines() if line.strip())


def iter_history_blobs() -> list[tuple[str, str]]:
    """Все уникальные блобы всех коммитов: (sha, path)."""
    res = subprocess.run(["git", "-C", str(ROOT), "rev-list", "--objects", "--all"],
                         capture_output=True, text=True, check=False)
    seen: dict[str, str] = {}
    for line in res.stdout.splitlines():
        parts = line.split(" ", 1)
        if len(parts) == 2:
            seen.setdefault(parts[0], parts[1])
    return sorted(seen.items())


def git_blob(sha: str) -> bytes:
    res = subprocess.run(["git", "-C", str(ROOT), "cat-file", "blob", sha],
                         capture_output=True, check=False)
    return res.stdout


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    mode = sys.argv[1] if len(sys.argv) > 1 else "--staged"
    denylist = load_denylist()
    problems: list[str] = []

    if mode == "--history":
        for sha, path in iter_history_blobs():
            if path.endswith((".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico")):
                continue
            blob = git_blob(sha)
            if b"\x00" in blob[:4096]:
                continue
            text = blob.decode("utf-8", errors="replace")
            problems.extend(scan_text(f"commit:{sha[:8]}:{path}", text, denylist))
    else:
        names = iter_working_files() if mode == "--all" else iter_staged_files()
        for name in names:
            path = ROOT / name
            if not path.is_file():
                continue
            binary_problem = check_binary(name)
            if binary_problem:
                problems.extend(binary_problem)
            if not is_text_file(path):
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
            problems.extend(scan_text(name, text, denylist))

    print(f"brand_sweep: режим {mode}, denylist-маркеров: {len(denylist)}")
    if problems:
        print(f"brand_sweep: НАЙДЕНО {len(problems)} проблем(ы):")
        for line in problems[:80]:
            print("  -", line)
        if len(problems) > 80:
            print(f"  ... и ещё {len(problems) - 80}")
        print("brand_sweep: коммит заблокирован.")
        return 1
    print("brand_sweep: чисто.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
