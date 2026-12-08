@echo off
title WaveDesk - Installer
cd /d "%~dp0"
echo [1/3] Checking Python...
set "PY_CMD="
where py >nul 2>&1 && set "PY_CMD=py -3.12"
if "%PY_CMD%"=="" (where python >nul 2>&1 && set "PY_CMD=python")
if "%PY_CMD%"=="" (
    echo ERROR: Python not found. Install Python 3.12 and check 'Add to PATH'.
    pause
    exit /b 1
)
if not exist "venv\Scripts\python.exe" (
    echo [2/3] Creating virtual environment...
    %PY_CMD% -m venv venv
)
echo [2/3] Installing requirements...
"venv\Scripts\python.exe" -m pip install --upgrade pip
"venv\Scripts\python.exe" -m pip install -r requirements.txt
echo [3/3] Creating Desktop shortcut...
"venv\Scripts\python.exe" create_shortcut.py
echo.
echo Done! Launch WaveDesk via the Desktop shortcut or start_app.bat.
pause
