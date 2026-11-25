@echo off
cd /d %~dp0
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8420 --reload --reload-dir app
) else (
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8420 --reload --reload-dir app
)
