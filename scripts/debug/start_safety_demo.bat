@echo off
chcp 65001 >nul
setlocal
rem Synthetic landmarks only: no camera. T triggers, A acknowledges, U stands, R resets.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m tools.safety_monitor --demo %*
if errorlevel 1 (
    echo Safety demo failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
