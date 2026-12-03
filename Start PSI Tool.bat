@echo off
title PageSpeed Bulk Tester
cd /d "%~dp0"

rem ---- First run: create the Python environment and install libraries ----
if not exist ".venv\Scripts\python.exe" (
    echo Setting up for the first time, this takes about a minute...
    where python >nul 2>nul
    if errorlevel 1 (
        echo.
        echo Python is not installed. Download it from https://www.python.org/downloads/
        echo and tick "Add python.exe to PATH" during installation, then run this again.
        pause
        exit /b 1
    )
    python -m venv .venv || (echo Could not create the Python environment. & pause & exit /b 1)
)
".venv\Scripts\python.exe" -m pip install -q --disable-pip-version-check -r requirements.txt || (echo Could not install the required libraries. Check your internet connection. & pause & exit /b 1)

echo.
echo  =====================================================
echo    PageSpeed Bulk Tester is running.
echo    Opening http://localhost:8765 in your browser...
echo    Keep this window open while you use the tool.
echo    Close this window to stop the tool.
echo  =====================================================
echo.
start "" /min cmd /c "timeout /t 3 /nobreak >nul & start http://localhost:8765"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8765 --log-level warning
pause
