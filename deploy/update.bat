@echo off
rem Auto-update do FM App (Windows). Puxa o branch de deploy do GitHub.
rem NAO precisa reiniciar nada: o run.bat roda uvicorn com --reload, que
rem recarrega o codigo sozinho quando os arquivos mudam. Seguro: --ff-only
rem (nunca sobrescreve commit local). NAO mexe no MT5 (recompilar .mq5 e
rem re-anexar EA e manual). Agende no Agendador de Tarefas a cada 2 min.
setlocal
cd /d "%~dp0.."

for /f %%i in ('git rev-parse HEAD') do set LOCAL=%%i
git fetch --quiet origin
for /f %%i in ('git rev-parse @{u}') do set REMOTE=%%i

if "%LOCAL%"=="%REMOTE%" (
  echo [update] ja atualizado
  goto :eof
)

git merge --ff-only --quiet @{u}
if errorlevel 1 (
  echo [update] ABORTADO: commits locais divergentes. Resolva a mao.
  goto :eof
)

rem reinstala deps so se requirements mudou
git diff --name-only %LOCAL% %REMOTE% | findstr /r "^backend/requirements" >nul
if not errorlevel 1 (
  echo [update] requirements mudaram, reinstalando deps
  call backend\.venv\Scripts\python -m pip install -q -r backend\requirements-dev.txt
)

rem avisa se algum indicador/EA mudou (recompilar no MT5 e manual)
git diff --name-only %LOCAL% %REMOTE% | findstr /r "^mql5/" >nul
if not errorlevel 1 echo [update] ATENCAO: .mq5 mudou - recompile no MT5 e re-anexe.

echo [update] atualizado. O uvicorn --reload aplica o codigo novo sozinho.
