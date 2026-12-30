@echo off
chcp 65001 >nul
setlocal
rem Use the existing project environment; no new dependency or model download.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -X utf8 -m tools.elbow_training %*
if errorlevel 1 (
    echo Elbow training failed. Read the error above and see docs/USAGE.md.
    pause
    exit /b 1
)
