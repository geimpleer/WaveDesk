@echo off
cd /d "%~dp0"
if exist "venv\Scripts\pythonw.exe" (
    start "" "venv\Scripts\pythonw.exe" app.py %*
    exit /b 0
)
where pythonw >nul 2>&1
if %errorlevel%==0 (
    start "" pythonw app.py %*
    exit /b 0
)
where py >nul 2>&1
if %errorlevel%==0 (
    start "" pyw -3.12 app.py %*
    exit /b 0
)
where python >nul 2>&1
if %errorlevel%==0 (
    python app.py %*
    exit /b %errorlevel%
)
echo Python 3.11+ not found. Run install.bat or install Python from python.org.
pause
