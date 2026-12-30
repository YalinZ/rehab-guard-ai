@echo off
chcp 65001 >nul
setlocal
rem Reuse the installed environment and local model; no download on startup.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m tools.feature_preview %*
if errorlevel 1 (
    echo Feature preview failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
