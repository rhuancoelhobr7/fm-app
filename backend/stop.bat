@echo off
echo Encerrando backend do FM App na porta 8420...
set FOUND=0
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8420 ^| findstr LISTENING') do (
    taskkill /f /t /pid %%a >nul 2>&1
    set FOUND=1
)
if %FOUND%==1 (
    echo Backend finalizado com sucesso!
) else (
    echo Nenhum processo rodando na porta 8420.
)
timeout /t 2 >nul
