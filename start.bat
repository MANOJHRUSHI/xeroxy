@echo off
setlocal EnableExtensions

cd /d "%~dp0"
set "ROOT=%~dp0"
set "NO_BROWSER=0"
set "TEST_MODE=0"
set "NON_INTERACTIVE=0"
set "HEADLESS=0"

:parse_args
if "%~1"=="" goto args_done
if /I "%~1"=="--no-browser" set "NO_BROWSER=1"
if /I "%~1"=="--test-mode" set "TEST_MODE=1"
if /I "%~1"=="--non-interactive" set "NON_INTERACTIVE=1"
if /I "%~1"=="--headless" set "HEADLESS=1"
shift
goto parse_args
:args_done

set "HEADLESS_FLAG="
if "%HEADLESS%"=="1" set "HEADLESS_FLAG=-Headless"

echo ============================================================================
echo   SmartPrint QR System - Starting All Services
echo ============================================================================
echo.

REM ---------------------------------------------------------------------------
REM 1. Pre-flight check (ensure setup.bat was run)
REM ---------------------------------------------------------------------------
set "NEED_SETUP=0"
if not exist "%ROOT%.env" set "NEED_SETUP=1"
if not exist "%ROOT%backend\.venv\Scripts\python.exe" set "NEED_SETUP=1"
if not exist "%ROOT%print-agent\.venv\Scripts\python.exe" set "NEED_SETUP=1"
if not exist "%ROOT%frontend\node_modules" set "NEED_SETUP=1"

if "%NEED_SETUP%"=="0" goto :preflight_ok
echo [WARN] Environment is not fully initialized ^(missing .env, .venv, or node_modules^).
if "%NON_INTERACTIVE%"=="1" (
    echo [ERROR] Run setup.bat first before calling start.bat --non-interactive.
    exit /b 1
)
choice /C YN /M "Run setup.bat automatically now"
if errorlevel 2 (
    echo [ERROR] Cannot start until setup.bat completes.
    pause
    exit /b 1
)
call "%ROOT%setup.bat" --non-interactive
if errorlevel 1 (
    echo [ERROR] setup.bat failed.
    pause
    exit /b 1
)
:preflight_ok

set "BACKEND_PY=%ROOT%backend\.venv\Scripts\python.exe"
set "AGENT_PY=%ROOT%print-agent\.venv\Scripts\python.exe"

REM ---------------------------------------------------------------------------
REM 2. Start PostgreSQL & Ensure Migrations Are Up to Date
REM ---------------------------------------------------------------------------
echo [1/4] Ensuring PostgreSQL is running...
powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\db-start.ps1"
if errorlevel 1 (
    echo [ERROR] Failed to start PostgreSQL. Run setup.bat or check PostgreSQL installation.
    goto :fail
)

"%BACKEND_PY%" "%ROOT%scripts\bootstrap_db.py" --create-db
if errorlevel 1 (
    echo [ERROR] Database connection check failed. Verify .env DATABASE_URL.
    goto :fail
)

pushd "%ROOT%backend"
"%BACKEND_PY%" -m alembic upgrade head
if errorlevel 1 (
    popd
    echo [ERROR] Alembic migration failed.
    goto :fail
)
popd

"%BACKEND_PY%" "%ROOT%scripts\bootstrap_db.py" --seed-admin >nul 2>&1

REM ---------------------------------------------------------------------------
REM 3. Start Backend API (port 8000)
REM ---------------------------------------------------------------------------
echo.
echo [2/4] Starting FastAPI Backend on http://127.0.0.1:8000 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2; if ($r.status -eq 'ok') { exit 0 } else { exit 1 } } catch { exit 1 }"
if not errorlevel 1 (
    echo [OK] Backend is already running and healthy on port 8000.
    goto :backend_ready
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = New-Object System.Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1', 8000); $c.Close(); exit 0 } catch { exit 1 }"
if not errorlevel 1 (
    echo [ERROR] Port 8000 is already occupied by another process that is not SmartPrint Backend.
    echo         Free port 8000 or run stop.bat and try again.
    goto :fail
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start_component.ps1" -Component backend -RootDir "%ROOT%." %HEADLESS_FLAG%
if errorlevel 1 (
    echo [ERROR] Failed to launch Backend process.
    goto :fail
)
echo     Waiting for backend health check...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok = $false; for ($i=0; $i -lt 25; $i++) { try { $r = Invoke-RestMethod -Uri 'http://127.0.0.1:8000/health' -TimeoutSec 2; if ($r.status -eq 'ok') { $ok = $true; break } } catch {}; Start-Sleep -Seconds 1 }; if (-not $ok) { exit 1 }"
if errorlevel 1 (
    echo [ERROR] Backend did not become healthy on http://127.0.0.1:8000/health within 25s.
    echo         Check logs\backend.err.log or the SmartPrint Backend window for details.
    goto :fail
)
echo [OK] Backend healthy at http://127.0.0.1:8000
:backend_ready

REM ---------------------------------------------------------------------------
REM 4. Start Frontend Web App (port 5173)
REM ---------------------------------------------------------------------------
echo.
echo [3/4] Starting Frontend Web App on http://localhost:5173 ...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$c = New-Object System.Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1', 5173); $c.Close(); exit 0 } catch { exit 1 }"
if not errorlevel 1 (
    echo [OK] Port 5173 is already active; assuming Frontend is running.
    goto :frontend_ready
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start_component.ps1" -Component frontend -RootDir "%ROOT%." %HEADLESS_FLAG%
if errorlevel 1 (
    echo [ERROR] Failed to launch Frontend process.
    goto :fail
)
echo     Waiting for frontend dev server...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ok = $false; for ($i=0; $i -lt 25; $i++) { try { $resp = Invoke-WebRequest -Uri 'http://127.0.0.1:5173' -UseBasicParsing -TimeoutSec 2; if ($resp.StatusCode -eq 200) { $ok = $true; break } } catch {}; Start-Sleep -Seconds 1 }; if (-not $ok) { exit 1 }"
if errorlevel 1 (
    echo [ERROR] Frontend dev server did not respond on http://127.0.0.1:5173 within 25s.
    echo         Check logs\frontend.err.log or the SmartPrint Frontend window for details.
    goto :fail
)
echo [OK] Frontend ready at http://localhost:5173
:frontend_ready

REM ---------------------------------------------------------------------------
REM 5. Start Local Windows Print Agent (if configured)
REM ---------------------------------------------------------------------------
echo.
echo [4/4] Checking Print Agent configuration...
if not exist "%ROOT%print-agent\config.yaml" (
    copy /Y "%ROOT%print-agent\config.example.yaml" "%ROOT%print-agent\config.yaml" >nul
)

"%AGENT_PY%" -c "import sys; from pathlib import Path; import yaml; d=yaml.safe_load(Path(r'%ROOT%print-agent\config.yaml').read_text(encoding='utf-8')) or {}; tok=str(d.get('device_token','')); code=str(d.get('device_code','')); sys.exit(0 if tok and 'REPLACE_WITH' not in tok and code and code != 'DEV-XXXXXX' else 2)"
if errorlevel 1 goto :agent_unconfigured

set "AGENT_TEST_FLAG="
if "%TEST_MODE%"=="1" set "AGENT_TEST_FLAG=-TestMode"

powershell -NoProfile -ExecutionPolicy Bypass -Command "$procs = Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.Name -like 'python*' -and $_.CommandLine -like '*agent.main*' }; if ($procs) { exit 0 } else { exit 1 }"
if not errorlevel 1 (
    echo [OK] Print Agent is already running.
    goto :agent_done
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%ROOT%scripts\start_component.ps1" -Component agent -RootDir "%ROOT%." %AGENT_TEST_FLAG% %HEADLESS_FLAG%
if errorlevel 1 (
    echo [WARN] Failed to launch Print Agent.
    goto :agent_done
)
echo [OK] Print Agent launched.
goto :agent_done

:agent_unconfigured
echo [INFO] Print Agent is not paired yet ^(print-agent\config.yaml has placeholder credentials^).
echo        1. Open http://localhost:5173/register-shop ^(or sign in to Shop Dashboard^).
echo        2. Go to Printers ^& Agents, register a PC, and save config.yaml into print-agent\.
echo        3. Re-run start.bat to launch the Print Agent automatically.
:agent_done

REM ---------------------------------------------------------------------------
REM 6. Open Browser
REM ---------------------------------------------------------------------------
if "%NO_BROWSER%"=="0" (
    start "" "http://localhost:5173"
)

echo.
echo ============================================================================
echo   SmartPrint QR System is Running!
echo ============================================================================
echo   Web App      : http://localhost:5173
echo   API Docs     : http://127.0.0.1:8000/docs
echo   Health Check : http://127.0.0.1:8000/health
echo   Stop All     : Run stop.bat
echo ============================================================================
echo.
exit /b 0

:fail
echo.
echo ============================================================================
echo   Startup failed. Review the error above.
echo ============================================================================
if "%NON_INTERACTIVE%"=="0" pause
exit /b 1
