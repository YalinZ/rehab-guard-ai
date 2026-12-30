@echo off
chcp 65001 >nul
setlocal
rem Unified camera app: keyboard and mouse share the same actions.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 main.py %*
if errorlevel 1 (
    echo Application failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
