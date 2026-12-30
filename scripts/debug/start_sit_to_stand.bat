@echo off
chcp 65001 >nul
setlocal
rem Reuse the local pose model and environment; no network installation.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m tools.sit_to_stand_training %*
if errorlevel 1 (
    echo Sit-to-stand training failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
