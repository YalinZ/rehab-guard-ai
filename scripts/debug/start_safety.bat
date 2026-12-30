@echo off
chcp 65001 >nul
setlocal
rem Camera safety monitor: C calibrates, Space arms, A acknowledges, R resets.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m tools.safety_monitor %*
if errorlevel 1 (
    echo Safety monitor failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
