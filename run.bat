@echo off
setlocal EnableExtensions

set "PROJECT_ROOT=%~dp0"
if "%PROJECT_ROOT:~-1%"=="\" set "PROJECT_ROOT=%PROJECT_ROOT:~0,-1%"
cd /d "%PROJECT_ROOT%"

echo ================================================
echo        NOBETH ANALYTICS CRM
echo ================================================
echo.
echo [START] Preparing application

echo [CHECK] Python environment
python --version >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.11+ was not found on PATH.
    echo         Please install Python 3.11+ and try again.
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)

if not exist "%PROJECT_ROOT%\.venv\Scripts\python.exe" (
    echo [SETUP] Creating virtual environment .venv
    python -m venv "%PROJECT_ROOT%\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        if not defined CRM_NO_PAUSE pause
        exit /b 1
    )
)
set "VENV_PY=%PROJECT_ROOT%\.venv\Scripts\python.exe"
echo [OK] Virtual environment ready

echo [CHECK] Dependencies
"%VENV_PY%" -c "import fastapi, uvicorn, sqlalchemy, alembic, jinja2, dotenv, pydantic_settings, argon2, itsdangerous, multipart, email_validator, tzdata" >nul 2>&1
if errorlevel 1 (
    echo [SETUP] Installing Python dependencies from requirements.txt
    "%VENV_PY%" -m pip install -r "%PROJECT_ROOT%\requirements.txt"
    if errorlevel 1 (
        echo [ERROR] Failed to install dependencies.
        if not defined CRM_NO_PAUSE pause
        exit /b 1
    )
)
echo [OK] Dependencies ready

echo [CHECK] Environment configuration
if not exist "%PROJECT_ROOT%\.env" (
    if exist "%PROJECT_ROOT%\.env.example" (
        echo [SETUP] Creating .env from .env.example with a secure random session secret
        "%VENV_PY%" -c "import secrets, pathlib; src=pathlib.Path('.env.example').read_text(encoding='utf-8'); sec=secrets.token_urlsafe(48); pathlib.Path('.env').write_text(src.replace('SESSION_SECRET_KEY=', f'SESSION_SECRET_KEY={sec}', 1), encoding='utf-8')"
        if errorlevel 1 (
            echo [ERROR] Failed to initialize .env file.
            if not defined CRM_NO_PAUSE pause
            exit /b 1
        )
    ) else (
        echo [ERROR] Neither .env nor .env.example exists.
        if not defined CRM_NO_PAUSE pause
        exit /b 1
    )
)

if not exist "%PROJECT_ROOT%\data" mkdir "%PROJECT_ROOT%\data"
if not exist "%PROJECT_ROOT%\data\backups" mkdir "%PROJECT_ROOT%\data\backups"

echo [CHECK] Database
"%VENV_PY%" -m alembic upgrade head
if errorlevel 1 (
    echo [ERROR] Database migration failed.
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)
"%VENV_PY%" -m app.cli seed-courses
if errorlevel 1 (
    echo [ERROR] Official course catalog check failed.
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)
echo [OK] Database ready

"%VENV_PY%" -m app.cli has-admin >nul 2>&1
if errorlevel 2 (
    echo.
    echo [SETUP] No administrator account exists yet. Create your primary staff login:
    "%VENV_PY%" -m app.cli create-admin
    if errorlevel 1 (
        echo [ERROR] Admin account creation failed. Run: .venv\Scripts\python.exe -m app.cli create-admin
        if not defined CRM_NO_PAUSE pause
        exit /b 1
    )
)

"%VENV_PY%" -m app.launcher
if errorlevel 1 (
    if not defined CRM_NO_PAUSE pause
    exit /b 1
)

endlocal
