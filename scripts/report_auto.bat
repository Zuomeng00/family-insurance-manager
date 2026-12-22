@echo off
chcp 65001 >nul
rem Auto-generate the policy custody report when data changed.
rem Double-click = check once. For watch mode: report_auto.bat --watch 300
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Please run start.bat first.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" "scripts\report_auto.py" %*
if errorlevel 1 (
    echo.
    echo [ERROR] report_auto failed, see messages above.
    pause
)
