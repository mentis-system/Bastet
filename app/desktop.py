"""Оболочка Бастет для ПК (релиз 1): окно на WebView2 + ядро в фоне.

Запуск:
    python -m app.desktop            # обычное окно, пульт с телефона включён
    python -m app.desktop --no-lan   # окно без доступа из сети
    python -m app.desktop --port 8899

Ядро поднимается в отдельном потоке тем же кодом, что и `python -m
core.server`, поэтому окно и браузер показывают один и тот же интерфейс
и одну и ту же базу. Если WebView2 Runtime не установлен (или окно
не создалось), приложение честно предлагает открыть браузер.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

DEFAULT_PORT = int(os.getenv("BASTET_PORT", "8765"))


def _start_core(port: int, lan: bool) -> threading.Thread:
    """Поднимает ядро в фоновом потоке (тот же сервер, что и для браузера)."""
    os.environ["BASTET_PORT"] = str(port)
    os.environ["BASTET_HOST"] = "127.0.0.1"
    os.environ["BASTET_LAN"] = "1" if lan else "0"

    from core import server as srv

    def run() -> None:
        try:
            asyncio.run(srv.main())
        except Exception as exc:  # noqa: BLE001 — падение ядра не должно вешать окно
            print(f"Ядро Бастет остановилось с ошибкой: {exc}", file=sys.stderr)

    thread = threading.Thread(target=run, name="bastet-core", daemon=True)
    thread.start()
    return thread


def _wait_ready(port: int, timeout: float = 30.0) -> bool:
    """Ждёт, пока ядро начнёт отвечать на /api/health."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/health",
                                        timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.4)
    return False


def _webview2_available() -> bool:
    """Проверка WebView2 Runtime (его ставит pywebview на Windows)."""
    if sys.platform != "win32":
        return True
    import winreg

    key = r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, key) as handle:
                version, _ = winreg.QueryValueEx(handle, "pv")
                if str(version):
                    return True
        except OSError:
            continue
    return False


def _open_window(url: str, port: int) -> int:
    """Открывает окно приложения; при неудаче — обычный браузер."""
    try:
        import webview
    except ImportError:
        print("Не найден pywebview — открываю в браузере.", file=sys.stderr)
        return _open_browser(url)

    if not _webview2_available():
        print("Не найден Microsoft Edge WebView2 Runtime — открываю в браузере.",
              file=sys.stderr)

    def on_loaded() -> None:
        print(f"Бастет открыт: {url}")

    try:
        webview.create_window("Бастет", url, width=1280, height=860,
                              min_size=(900, 640), on_top=False)
        webview.start(on_loaded)
        return 0
    except Exception as exc:  # noqa: BLE001 — окно может не создаться без GUI
        print(f"Окно не открылось ({exc}) — открываю в браузере.", file=sys.stderr)
        return _open_browser(url)


def _open_browser(url: str) -> int:
    import webbrowser

    webbrowser.open(url)
    print(f"Бастет открыт в браузере: {url}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Бастет: приложение для ПК")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"порт ядра (по умолчанию {DEFAULT_PORT})")
    parser.add_argument("--no-lan", action="store_true",
                        help="не открывать доступ с телефона в локальной сети")
    args = parser.parse_args(argv)

    lan = not args.no_lan
    _start_core(args.port, lan)
    if not _wait_ready(args.port):
        print("Ядро не ответило — проверьте лог и свободный порт.", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{args.port}/"
    return _open_window(url, args.port)


if __name__ == "__main__":
    raise SystemExit(main())
