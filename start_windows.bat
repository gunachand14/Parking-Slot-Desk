@echo off
setlocal
cd /d "%~dp0"

set "PY_CMD="
where python >nul 2>&1 && set "PY_CMD=python"
if "%PY_CMD%"=="" (
    where py >nul 2>&1 && set "PY_CMD=py -3"
)

if "%PY_CMD%"=="" (
    echo Error: Python 3 is not installed or not on PATH.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Creating virtual environment...
    %PY_CMD% -m venv .venv
    if errorlevel 1 (
        echo Failed to create virtual environment.
        pause
        exit /b 1
    )
)

".venv\Scripts\python.exe" -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo Installing dependencies...
    ".venv\Scripts\pip.exe" install -r requirements.txt
    if errorlevel 1 (
        echo Failed to install dependencies.
        pause
        exit /b 1
    )
)

start "" /b cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:5000"

echo Starting Parking Slot Desk at http://127.0.0.1:5000 ...
echo Press Ctrl+C to stop the server.
".venv\Scripts\python.exe" python_app.py

if errorlevel 1 pause
