@echo off
echo ╔══════════════════════════════════════════════╗
echo ║   Lugat — Установка и сборка (Windows)       ║
echo ╚══════════════════════════════════════════════╝
echo.

:: Check Python
python --version >nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден. Установите Python 3.11+ с python.org
    pause
    exit /b 1
)

echo [1/3] Устанавливаем зависимости...
pip install -r requirements.txt --quiet
if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить зависимости
    pause
    exit /b 1
)

echo [2/3] Зависимости установлены.
echo.
echo [3/3] Запускаем приложение...
python main.py
