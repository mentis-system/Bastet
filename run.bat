@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Bastet

:: Находим Python. preferring .venv312 (it has piper-tts + websockets).
if exist ".venv312\Scripts\python.exe" (
    set PY=.venv312\Scripts\python.exe
) else if exist "python\python.exe" (
    set PY=python\python.exe
) else if exist "C:\Python315\python.exe" (
    set PY=C:\Python315\python.exe
) else (
    echo Python не найден. Установите Python 3.11+.
    pause
    exit /b 1
)

:: Проверяем модуль websockets
%PY% -c "import websockets" 2>nul
if errorlevel 1 (
    echo Устанавливаем websockets...
    %PY% -m pip install --user websockets
    if errorlevel 1 (
        echo Не удалось установить websockets.
        pause
        exit /b 1
    )
)

:: Запускаем сервер в отдельном окне (чтобы видеть ошибки, если они будут)
set BASTET_PORT=8080
start "Bastet Server" %PY% app\run_core.py

:: Ждём пока сервер поднимется (проверка через PowerShell, не curl)
setlocal EnableDelayedExpansion
set SERVER_UP=0
for /L %%i in (1,1,30) do (
    %PY% -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health', timeout=1)" 2>nul
    if errorlevel 0 (
        set SERVER_UP=1
        goto browser
    )
    timeout /t 1 >nul 2>&1
)

:browser
if "%SERVER_UP%"=="1" (
    start "" http://127.0.0.1:8080
    echo Открыто в браузере: http://127.0.0.1:8080
) else (
    echo Сервер не отвечает. Окно сервера можно свернуть, не закрывать.
    start "" http://127.0.0.1:8080
)

echo Окно сервера можно свернуть, не закрывать.
pause
