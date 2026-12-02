@echo off
setlocal EnableExtensions

cd /d "%~dp0"
set "ROOT=%~dp0"
set "NON_INTERACTIVE=0"
set "RECREATE_VENV=0"

:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="--non-interactive" set "NON_INTERACTIVE=1"
if /I "%~1"=="--yes" set "NON_INTERACTIVE=1"
if /I "%~1"=="--recreate-venv" set "RECREATE_VENV=1"
shift
goto parse_args
:args_done

echo ============================================================================
echo   SmartPrint QR System - Full Scratch Setup
echo ============================================================================
echo.

REM ---------------------------------------------------------------------------
REM 1. Detect or Install Python 3.10+
REM ---------------------------------------------------------------------------
call :detect_python
if defined SYS_PY goto :python_ok

echo [INFO] Python 3.10+ not found. Attempting automatic installation via winget...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\install-prereqs.ps1" -Component python
if errorlevel 1 (
    echo [ERROR] Python 3.10 or newer could not be installed automatically.
    echo         Download Python 3.12 from https://www.python.org/downloads/
    echo         and check "Add python.exe to PATH" during installation.
    goto :fail
)
call :refresh_path
call :detect_python
if not defined SYS_PY (
    if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
        set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%PATH%"
        set "SYS_PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    )
)
if not defined SYS_PY (
    echo [ERROR] Python 3.12 was installed, but python.exe is not on PATH yet.
    echo         Close and reopen your terminal, then re-run setup.bat.
    goto :fail
)

:python_ok
for /f "delims=" %%V in ('"%SYS_PY%" --version 2^>^&1') do echo [OK] %%V

REM ---------------------------------------------------------------------------
REM 2. Detect or Install Node.js and npm
REM ---------------------------------------------------------------------------
call :detect_node
if "%NODE_OK%"=="1" goto :node_ok

echo [INFO] Node.js / npm not found. Attempting automatic installation via winget...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\install-prereqs.ps1" -Component node
if errorlevel 1 (
    echo [ERROR] Node.js was not found and could not be installed automatically.
    echo         Install Node.js 20+ LTS from https://nodejs.org/ and retry setup.bat.
    goto :fail
)
call :refresh_path
if exist "C:\Program Files\nodejs\node.exe" set "PATH=C:\Program Files\nodejs;%PATH%"
call :detect_node
if not "%NODE_OK%"=="1" (
    echo [ERROR] Node.js was installed, but node/npm.cmd is not on PATH yet.
    echo         Close and reopen your terminal, then re-run setup.bat.
    goto :fail
)

:node_ok
for /f "delims=" %%V in ('node --version 2^>^&1') do echo [OK] Node.js %%V

REM ---------------------------------------------------------------------------
REM 3. Check / Install / Start PostgreSQL 16
REM ---------------------------------------------------------------------------
echo.
echo [Step 1/6] Checking PostgreSQL 16...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\db-start.ps1" >nul 2>&1
if not errorlevel 1 (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\db-start.ps1"
    goto :pg_ok
)

echo [INFO] PostgreSQL 16 is not running or not installed. Installing/initializing PostgreSQL 16...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\install-prereqs.ps1" -Component postgres
if errorlevel 1 (
    echo [ERROR] PostgreSQL 16 could not be installed or started automatically.
    echo         Install PostgreSQL 16 ^(https://www.postgresql.org/download/windows/^)
    echo         or start the PostgreSQL Windows service, then re-run setup.bat.
    goto :fail
)
:pg_ok

REM ---------------------------------------------------------------------------
REM 4. Initialize .env
REM ---------------------------------------------------------------------------
echo.
echo [Step 2/6] Initializing .env configuration...
"%SYS_PY%" "%ROOT%scripts\configure_env.py" --init
if errorlevel 1 (
    echo [ERROR] Failed to initialize .env configuration.
    goto :fail
)

REM ---------------------------------------------------------------------------
REM 5. Backend Virtual Environment & Dependencies
REM ---------------------------------------------------------------------------
echo.
echo [Step 3/6] Setting up Backend Python virtual environment...
set "BACKEND_PY=%ROOT%backend\.venv\Scripts\python.exe"
if "%RECREATE_VENV%"=="1" (
    if exist "%ROOT%backend\.venv" rmdir /s /q "%ROOT%backend\.venv"
)
if not exist "%BACKEND_PY%" goto :create_backend_venv

"%BACKEND_PY%" -c "import sys, pathlib, fastapi, sqlalchemy, alembic, psycopg, fitz; assert pathlib.Path(sys.prefix).resolve() == pathlib.Path(r'%ROOT%backend\.venv').resolve()" >nul 2>&1
if errorlevel 1 (
    echo [WARN] Existing backend\.venv appears incomplete or moved; recreating...
    rmdir /s /q "%ROOT%backend\.venv"
)
:create_backend_venv
if not exist "%BACKEND_PY%" (
    "%SYS_PY%" -m venv "%ROOT%backend\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create backend\.venv.
        goto :fail
    )
)
"%BACKEND_PY%" -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo [WARN] pip upgrade returned non-zero; continuing with installed pip...
)
"%BACKEND_PY%" -m pip install -r "%ROOT%backend\requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install backend Python dependencies.
    goto :fail
)
echo [OK] Backend dependencies ready.

REM ---------------------------------------------------------------------------
REM 6. Database Creation, Alembic Migrations, & Super Admin Seed
REM ---------------------------------------------------------------------------
echo.
echo [Step 4/6] Preparing PostgreSQL database and running migrations...
"%BACKEND_PY%" "%ROOT%scripts\bootstrap_db.py" --create-db
if not errorlevel 1 goto :db_ready

if "%NON_INTERACTIVE%"=="1" (
    echo [ERROR] PostgreSQL authentication or connection failed. Check DATABASE_URL in .env.
    goto :fail
)
echo.
echo [ACTION] Could not connect using DATABASE_URL in .env.
set "PG_PASS_INPUT="
set /p "PG_PASS_INPUT=Enter your PostgreSQL 'postgres' password (or press Enter to abort): "
if not defined PG_PASS_INPUT (
    echo [ERROR] Setup aborted. Update DATABASE_URL in .env and re-run setup.bat.
    goto :fail
)
"%SYS_PY%" "%ROOT%scripts\configure_env.py" --set-db-password-env PG_PASS_INPUT
set "PG_PASS_INPUT="
if errorlevel 1 goto :fail
"%BACKEND_PY%" "%ROOT%scripts\bootstrap_db.py" --create-db
if errorlevel 1 (
    echo [ERROR] Still unable to connect to PostgreSQL with that password.
    goto :fail
)
:db_ready

pushd "%ROOT%backend"
"%BACKEND_PY%" -m alembic upgrade head
if errorlevel 1 (
    popd
    echo [ERROR] Alembic database migration failed.
    goto :fail
)
popd

"%BACKEND_PY%" "%ROOT%scripts\bootstrap_db.py" --seed-admin
if errorlevel 1 (
    echo [ERROR] Failed to verify or seed initial Super Admin account.
    goto :fail
)

REM ---------------------------------------------------------------------------
REM 7. Print Agent Virtual Environment & Config
REM ---------------------------------------------------------------------------
echo.
echo [Step 5/6] Setting up Print Agent Python virtual environment...
set "AGENT_PY=%ROOT%print-agent\.venv\Scripts\python.exe"
if "%RECREATE_VENV%"=="1" (
    if exist "%ROOT%print-agent\.venv" rmdir /s /q "%ROOT%print-agent\.venv"
)
if not exist "%AGENT_PY%" goto :create_agent_venv

"%AGENT_PY%" -c "import sys, pathlib, httpx, fitz, yaml, pydantic, win32print; assert pathlib.Path(sys.prefix).resolve() == pathlib.Path(r'%ROOT%print-agent\.venv').resolve()" >nul 2>&1
if errorlevel 1 (
    echo [WARN] Existing print-agent\.venv appears incomplete or moved; recreating...
    rmdir /s /q "%ROOT%print-agent\.venv"
)
:create_agent_venv
if not exist "%AGENT_PY%" (
    "%SYS_PY%" -m venv "%ROOT%print-agent\.venv"
    if errorlevel 1 (
        echo [ERROR] Failed to create print-agent\.venv.
        goto :fail
    )
)
"%AGENT_PY%" -m pip install --upgrade pip --quiet
"%AGENT_PY%" -m pip install -r "%ROOT%print-agent\requirements.txt"
if errorlevel 1 (
    echo [ERROR] Failed to install print-agent Python dependencies.
    goto :fail
)

if not exist "%ROOT%print-agent\config.yaml" (
    copy /Y "%ROOT%print-agent\config.example.yaml" "%ROOT%print-agent\config.yaml" >nul
    echo [OK] Created print-agent\config.yaml from config.example.yaml.
) else (
    echo [OK] Preserved existing print-agent\config.yaml.
)

REM ---------------------------------------------------------------------------
REM 8. Frontend Dependencies & Production Build Check
REM ---------------------------------------------------------------------------
echo.
echo [Step 6/6] Installing Frontend packages and verifying build...
pushd "%ROOT%frontend"
call npm.cmd install
if errorlevel 1 (
    popd
    echo [ERROR] npm install failed in frontend\.
    goto :fail
)
call npm.cmd run build
if errorlevel 1 (
    popd
    echo [ERROR] Frontend build verification failed.
    goto :fail
)
popd

echo.
echo ============================================================================
echo   Setup Complete!
echo ============================================================================
echo   Next step: Double-click start.bat ^(or run start.bat^) to launch:
echo     - PostgreSQL Database
echo     - FastAPI Backend ^(http://127.0.0.1:8000^)
echo     - React Frontend  ^(http://localhost:5173^)
echo     - Local Windows Print Agent ^(when device_token is configured^)
echo ============================================================================
echo.
if "%NON_INTERACTIVE%"=="0" pause
exit /b 0

:detect_python
set "SYS_PY="
where python >nul 2>&1
if not errorlevel 1 (
    python -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%P in ('where python') do if not defined SYS_PY set "SYS_PY=%%P"
    )
)
if defined SYS_PY exit /b 0
where py >nul 2>&1
if not errorlevel 1 (
    py -3 -c "import sys; assert sys.version_info >= (3, 10)" >nul 2>&1
    if not errorlevel 1 (
        for /f "delims=" %%P in ('py -3 -c "import sys; print(sys.executable)"') do set "SYS_PY=%%P"
    )
)
exit /b 0

:detect_node
set "NODE_OK=0"
where node >nul 2>&1
if errorlevel 1 exit /b 0
where npm.cmd >nul 2>&1
if errorlevel 1 exit /b 0
set "NODE_OK=1"
exit /b 0

:refresh_path
for /f "delims=" %%A in ('powershell -NoProfile -Command "[Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User')"') do set "PATH=%%A"
exit /b 0

:fail
echo.
echo ============================================================================
echo   Setup failed. Review the error message above.
echo ============================================================================
if "%NON_INTERACTIVE%"=="0" pause
exit /b 1
