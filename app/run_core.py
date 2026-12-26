#!/usr/bin/env python3
"""Wrapper to run core.server with correct sys.path for embedded Python.

Self-healing: the offline Piper voice needs the project venv (.venv312), which
is the only interpreter here with piper-tts installed. If we are started with a
Python that lacks piper (e.g. a bare system Python), we relaunch ourselves with
the venv interpreter so TTS keeps working no matter how the server is launched.
"""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

# Добавляем директорию с пакетом core в sys.path ДО импорта
APP_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(APP_DIR))

ROOT = APP_DIR.parent
VENV_PY = ROOT / ".venv312" / "Scripts" / "python.exe"


def _ensure_piper_runtime() -> None:
    """Relaunch with the project venv if the current interpreter has no piper."""
    if importlib.util.find_spec("piper") is not None:
        return  # current interpreter already has piper-tts
    if os.environ.get("BASTET_VENV_CHILD") == "1":
        return  # already relaunched once — don't loop
    if not VENV_PY.exists():
        return  # no venv to fall back to; let the server report honestly
    print(f"[run_core] piper missing in {sys.executable}; "
          f"relaunching with {VENV_PY}", flush=True)
    env = dict(os.environ)
    env["BASTET_VENV_CHILD"] = "1"
    rc = subprocess.run([str(VENV_PY), str(Path(__file__).resolve())],
                        env=env, check=False).returncode
    sys.exit(rc)


_ensure_piper_runtime()

print(f"[run_core] executable={sys.executable} prefix={sys.prefix} "
      f"piper={importlib.util.find_spec('piper') is not None}", flush=True)

# Также добавляем site-packages embedded Python
python_dir = Path(sys.executable).parent
site_packages = python_dir / "Lib" / "site-packages"
if site_packages.exists():
    sys.path.insert(0, str(site_packages))

# Теперь импортируем и запускаем
from core import server as srv
import asyncio

if __name__ == "__main__":
    asyncio.run(srv.main())