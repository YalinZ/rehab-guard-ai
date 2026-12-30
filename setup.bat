@echo off
chcp 65001 >nul
setlocal
rem Prefer Python 3.12 launcher; fall back to python on PATH (also supports Anaconda).
cd /d "%~dp0"
py -3.12 --version >nul 2>&1
if not errorlevel 1 (
    py -3.12 -X utf8 -m tools.setup_project %*
) else (
    python -X utf8 -m tools.setup_project %*
)
if errorlevel 1 (
    echo Setup failed. See docs\DEPLOYMENT.md.
    pause
    exit /b 1
)
echo Ready. Double-click start_app.bat.
pause
