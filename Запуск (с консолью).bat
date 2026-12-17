@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo [Ошибка] Не найдено виртуальное окружение .venv.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" "main.py"
if errorlevel 1 (
    echo.
    echo Программа завершилась с ошибкой.
    pause
)
