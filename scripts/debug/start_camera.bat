@echo off
chcp 65001 >nul
setlocal
rem Change to project directory so module imports work from a double-click.
cd /d "%~dp0..\.."
if not exist ".venv\Scripts\python.exe" (
    echo Run setup.bat first.
    pause
    exit /b 1
)
rem Forward optional CLI arguments, e.g. start_camera.bat --camera 1.
".venv\Scripts\python.exe" -X utf8 -m tools.camera_check %*
if errorlevel 1 (
    echo Camera check failed. Read the error above.
    pause
    exit /b 1
)
