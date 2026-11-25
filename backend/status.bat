@echo off
netstat -ano | findstr :8420 | findstr LISTENING >nul
if %errorlevel% equ 0 (
    echo [OK] O backend do FM App esta RODANDO em segundo plano na porta 8420.
) else (
    echo [X] O backend do FM App esta PARADO.
)
echo.
pause
