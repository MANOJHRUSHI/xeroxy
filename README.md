# QR-Based Smart Printing & Photocopy Management System

End-to-end prototype enabling customers to scan a shop's unique QR code, upload a PDF, configure print options, complete a **simulated Demo Payment** (no real money collected; real gateway integration deferred), and route verified print jobs securely to a local Windows Python Print Agent connected to a printer.

> [!NOTE]
> **Payment Notice (Prototype Mode):** Payments currently operate through `DemoPaymentService` (`payment_mode = DEMO`). All transactions are simulated for prototype testing—no real money is transferred, and no card numbers, CVVs, or UPI PINs are collected. Real payment gateway integration (e.g., Razorpay) is kept modular under `BasePaymentService` as a separate future enhancement.

## Architecture Overview

- **Frontend (`frontend/`)**: React, Vite, Tailwind CSS v4, React Router, Axios (Customer QR page, Demo Payment UI, Shop Owner & Staff Dashboard, Super Admin Console).
- **Backend (`backend/`)**: FastAPI, SQLAlchemy 2.0, Alembic, PostgreSQL 16, PyMuPDF (`fitz`), `qrcode`, JWT + RBAC (`CUSTOMER`, `SHOP_OWNER`, `STAFF`, `SUPER_ADMIN`), atomic print job queue, file retention cleanup.
- **Print Agent (`print-agent/`)**: Outbound-only HTTPS Windows Python Print Agent with PyMuPDF page rendering, `SimulatedPrinterBackend` (`--test-mode`), `WindowsSpoolerBackend` (`pywin32` GDI + `DEVMODE`), and PyInstaller packaging script.

## Implementation Status

- [x] **Phase 1**: Project setup, PostgreSQL schema (14 tables + Alembic), JWT authentication, 4 roles & shop isolation
- [x] **Phase 2**: Shop registration (`SHOP1001+`), default pricing, and downloadable QR code generation
- [x] **Phase 3**: Customer PDF upload validation, PyMuPDF page count detection, custom page-range validation, and server-side pricing
- [x] **Phase 4**: Modular Demo Payment System (`DemoPaymentService`, `orders` + `payments`, duplicate prevention, print job created & queued only after `SUCCESS`)
- [x] **Phase 5**: Print-job queue, device authentication, atomic claiming/locking, retry handling, status logs, and file retention cleanup
- [x] **Phase 6**: Python Print Agent with simulated printer mode (`--test-mode`) & end-to-end integration test
- [x] **Phase 7**: Windows 10/11 Print Spooler integration (`pywin32` GDI + `DEVMODE`) & PyInstaller build script
- [x] **Phase 8**: Customer mobile-first QR web app, Shop Owner Dashboard, and Staff Portal
- [x] **Phase 9**: Super Admin Console (overview, shops, subscriptions, devices, errors, audit logs, retention cleanup)
- [x] **Phase 10**: Full integration testing, security review, and complete documentation
- [ ] **Future Enhancement**: Real payment gateway integration (e.g., Razorpay) & physical hardware printer verification on shop floor

## Running the Project

### Quick Start (Windows One-Click)
1. **First-time setup on a new PC:** Run `setup.bat` (installs Python virtual environments, npm dependencies, creates `.env`, initializes PostgreSQL database & migrations, seeds an initial Super Admin if none exists, and builds the frontend).
2. **Start the entire system:** Run `start.bat` (starts PostgreSQL, FastAPI Backend on `:8000`, React Frontend on `:5173`, and the Print Agent if `print-agent/config.yaml` is paired; opens `http://localhost:5173`). Use `start.bat --test-mode` to run the Print Agent in simulated mode.
3. **Stop all services:** Run `stop.bat`.

See [docs/run-procedure.md](docs/run-procedure.md) for the complete step-by-step run, pairing, and troubleshooting procedure.

### Manual Service Commands

#### 1. Start PostgreSQL
```powershell
.\scripts\db-start.ps1
```

### 2. Run Backend API
```powershell
cd c:\Users\LENOVO\Desktop\xerox\backend
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```
Swagger API Docs: `http://localhost:8000/docs`

### 3. Run Frontend Web App
```powershell
cd c:\Users\LENOVO\Desktop\xerox\frontend
npm.cmd run dev -- --host 0.0.0.0 --port 5173
```
Web App URL: `http://localhost:5173`

### 4. Run Local Print Agent (Simulated Test Mode or Windows Spooler)
```powershell
cd c:\Users\LENOVO\Desktop\xerox\print-agent
# Register a device in Owner Dashboard -> Printers & Agents, then download/save config.yaml
# Make sure backend_url is http://127.0.0.1:8000/api/v1 for local dev (https:// is for TLS production)
.\.venv\Scripts\python.exe -m agent.main --config config.yaml --test-mode
# Or for Windows Print Spooler:
.\.venv\Scripts\python.exe -m agent.main --config config.yaml
```

### 5. Run All Automated Tests
```powershell
cd c:\Users\LENOVO\Desktop\xerox
.\backend\.venv\Scripts\python.exe -m pytest backend\tests print-agent\tests\test_agent_e2e.py -v
.\print-agent\.venv\Scripts\python.exe -m pytest print-agent\tests\test_agent_unit.py -v
```
