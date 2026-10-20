@echo off
chcp 65001 > nul
title Lügat — Установка и запуск

echo ================================================
echo   Lügat — Крымскотатарский словарь
echo   Установка зависимостей
echo ================================================
echo.

:: Проверка Python
python --version > nul 2>&1
if errorlevel 1 (
    echo [ОШИБКА] Python не найден!
    echo Установите Python 3.10+ с https://python.org
    pause
    exit /b 1
)

echo [OK] Python найден
echo.

:: Установка зависимостей
echo Устанавливаем зависимости...
pip install -r requirements.txt --quiet

if errorlevel 1 (
    echo [ОШИБКА] Не удалось установить зависимости
    pause
    exit /b 1
)

echo [OK] Зависимости установлены
echo.
echo Запускаем приложение...
echo.

python main.py

pause
