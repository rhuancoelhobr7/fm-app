@echo off
rem Backend do FM App (Windows). --reload faz o uvicorn recarregar o codigo
rem sozinho quando o auto-update (deploy\update.bat) faz git pull.
cd /d %~dp0
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8420 --reload --reload-dir app
) else (
    python -m uvicorn app.main:app --host 127.0.0.1 --port 8420 --reload --reload-dir app
)
pause
