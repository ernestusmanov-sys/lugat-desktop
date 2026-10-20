@echo off
chcp 65001 > nul
title Canli Lugat - Build EXE

echo ================================================
echo   Canli Lugat - Building Windows EXE
echo   Compatible: Windows 7 / 8 / 10 / 11
echo ================================================
echo.

python --version > nul 2>&1
if errorlevel 1 (
    echo ERROR: Python not found!
    echo Install Python 3.10+ from python.org
    echo Make sure to check "Add to PATH" during install
    pause
    exit /b 1
)

echo [1/4] Installing/updating dependencies...
pip install --upgrade pyinstaller PyQt6 PyQt6-Qt6 PyQt6-sip python-docx openpyxl pillow --quiet
if errorlevel 1 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)

echo [2/4] Cleaning previous build...
if exist "build" rmdir /s /q build
if exist "dist"  rmdir /s /q dist

echo [3/4] Building EXE...
pyinstaller lugat.spec --clean --noconfirm
if errorlevel 1 (
    echo ERROR: Build failed. Check output above.
    pause
    exit /b 1
)

echo [4/4] Copying data files...
if not exist "dist\Lugat\data" mkdir "dist\Lugat\data"

if exist "data\dictionary.db" (
    copy "data\dictionary.db" "dist\Lugat\data\dictionary.db" > nul
    echo   dictionary.db copied
) else (
    echo   WARNING: dictionary.db not found - users will need server connection
)

if exist "data\sync_config.json" (
    copy "data\sync_config.json" "dist\Lugat\data\sync_config.json" > nul
    echo   sync_config.json copied
)

echo.
echo ================================================
echo   SUCCESS!
echo   Ready folder: dist\Lugat\
echo.
echo   To share with users:
echo   - Zip the entire dist\Lugat\ folder
echo   - Users run Lugat.exe (no install needed)
echo.
echo   Compatible with Windows 7 SP1 and newer
echo ================================================
echo.
pause
