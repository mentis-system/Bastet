"""Простой HTTP-сервер для отдачи статических файлов (3D-модели, иконки) на порту 8081."""

import http.server
import socketserver
import os
import threading
from pathlib import Path

UI_DIR = Path(__file__).resolve().parent.parent / "ui"


class StaticHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(UI_DIR), **kwargs)

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def log_message(self, format, *args):
        pass  # Тише, не засоряем консоль


def start_static_server(port=8081):
    """Запускает HTTP-сервер статических файлов в фоновом потоке."""
    server = socketserver.TCPServer(("127.0.0.1", port), StaticHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server