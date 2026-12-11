@echo off
setlocal
set SCRIPT_DIR=%~dp0
powershell -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT_DIR%start_worker.ps1"
if errorlevel 1 (
    echo.
    echo [ERROR] SolidWorks worker exited with code %errorlevel%.
    pause
)
