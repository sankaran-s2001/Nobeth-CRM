@echo off
setlocal EnableExtensions

set "PROJECT_ROOT=%~dp0"
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
cd /d "%PROJECT_ROOT%"

echo ================================================
echo     NOBETH ANALYTICS CRM - DEMO MODE
echo ================================================
echo.

if not exist "%PROJECT_ROOT%\.venv\Scripts\python.exe" (
    echo [ERROR] Virtual environment .venv not found. Run run.bat once first to set up dependencies.
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)
set "VENV_PY=%PROJECT_ROOT%\.venv\Scripts\python.exe"

set "DEMO_MODE=true"
set "APP_ENV=development"
set "DATA_DIR=data\demo"
set "DATABASE_PATH=data\demo\nobeth_crm_demo.db"
set "BACKUP_DIR=data\demo\backups"
if not defined PORT set "PORT=8000"

"%VENV_PY%" -m app.cli seed-demo
if errorlevel 1 (
    echo [ERROR] Demo database seeding failed.
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)

echo.
"%VENV_PY%" -m app.launcher
if errorlevel 1 (
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)

endlocal

