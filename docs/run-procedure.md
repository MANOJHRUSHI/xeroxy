# SmartPrint QR System — Run & Setup Procedure

This guide provides step-by-step instructions to set up, start, use, verify, and stop the **SmartPrint QR System** on Windows.

---

## 1. System URLs & Services

When running, the system exposes:

| Service | Address / Location | Purpose |
|---|---|---|
| Frontend Web App | `http://localhost:5173` | Customer QR print flow, Shop Owner & Staff Dashboard, Super Admin Console |
| Backend FastAPI | `http://127.0.0.1:8000` | REST API, PDF validation, pricing engine, Demo Payment, Print Agent queue |
| Swagger API Docs | `http://127.0.0.1:8000/docs` | Interactive API documentation |
| Health Check | `http://127.0.0.1:8000/health` | Verifies API and PostgreSQL connection (`{"status":"ok","database":"connected"}`) |
| PostgreSQL 16 | `localhost:5432` (`smartprint`) | Persistent database for shops, orders, payments, print jobs, and audit logs |
| Windows Print Agent | `print-agent/` | Outbound-polling agent that renders PDFs and submits to Windows Spooler (or `--test-mode`) |

---

## 2. Running on an Already Configured Machine

1. **Start all services:**
   Double-click `start.bat` in the project root (or run from a terminal):
   ```bat
   start.bat
   ```
   - To force simulated printing (writes PNG page previews and `receipt.json` into `print-agent\simulated_prints\` instead of sending to a physical printer):
     ```bat
     start.bat --test-mode
     ```
   - Optional flags:
     - `--no-browser` — do not auto-open `http://localhost:5173`
     - `--headless` — run processes without opening console windows (logs saved to `logs\`)
     - `--non-interactive` — exit without pausing on prompts/errors

2. **What `start.bat` performs automatically:**
   - Checks that `.env`, `backend\.venv`, `print-agent\.venv`, and `frontend\node_modules` exist.
   - Starts PostgreSQL 16 (via `scripts\db-start.ps1`), verifies the `smartprint` database exists, and applies pending Alembic migrations (`alembic upgrade head`).
   - Launches the FastAPI Backend (`:8000`) and waits for `/health` to return `ok`.
   - Launches the React + Vite Frontend (`:5173`) and waits until it responds `200 OK`.
   - Launches the Print Agent if `print-agent\config.yaml` contains valid `device_code` and `device_token` credentials.
   - Opens `http://localhost:5173` in your default browser.

3. **Stop all services:**
   Run `stop.bat` in the project root:
   ```bat
   stop.bat
   ```
   *(If you also want to stop a local portable PostgreSQL instance, run `.\scripts\db-stop.ps1`.)*

---

## 3. Setting Up From Scratch on a New Windows PC

### Step 1: Install Prerequisites
1. **Python 3.10+** (recommended Python 3.12) — check **"Add python.exe to PATH"** during installation.
2. **Node.js 20+ LTS** (includes `npm.cmd`).
3. **PostgreSQL 16** running on port `5432`.

### Step 2: Run One-Click Setup
Copy or clone the project folder onto the new PC and double-click `setup.bat` (or run from Command Prompt):
```bat
setup.bat
```

`setup.bat` automatically handles:
1. Checking Python, Node.js, `npm.cmd`, and PostgreSQL availability.
2. Creating `.env` from `.env.example` with a fresh random `JWT_SECRET_KEY`.
3. Creating `backend\.venv` and `print-agent\.venv` (and recreating them if copied/moved from another machine), then installing all `requirements.txt` packages.
4. Connecting to PostgreSQL (prompting for your `postgres` password if `.env` needs updating), creating the `smartprint` database if missing, running `alembic upgrade head`, and seeding an initial Super Admin account if none exists:
   - **Email:** `admin@smartprint.com`
   - **Password:** `AdminPass123!`
5. Creating `print-agent\config.yaml` from `print-agent\config.example.yaml` if not present.
6. Installing frontend npm packages and verifying `npm run build`.

### Step 3: Start the System
Run:
```bat
start.bat
```

### Step 4: Pair the Print Agent (First Time on a New Shop)
1. Open `http://localhost:5173/register-shop` to register your print shop (you will receive a unique Shop Code like `SHOP1001` and a downloadable QR code PNG).
2. Open **Shop Dashboard** (`http://localhost:5173/owner`) → **Printers & Agents**.
3. Enter a computer name (e.g. `Counter PC 1`) and optional printer name, then click **Register Agent**.
4. Click **Download config.yaml** and save the file to `print-agent\config.yaml` (replacing the placeholder file).
5. Re-run `start.bat` (or `start.bat --test-mode`) to launch the paired Print Agent.

---

## 4. Using the Application Workflows

### A. Customer QR Printing Flow
1. Open `http://localhost:5173` and enter a Shop Code (e.g. `SHOP1001`), or navigate directly to `http://localhost:5173/shop/SHOP1001`.
2. Upload an unencrypted PDF (up to 25 MB). PyMuPDF verifies the file and detects total pages.
3. Configure **Color Mode** (`B&W` / `Color`), **Sides** (`Single-Sided` / `Double-Sided`), **Paper Size** (`A4` / `A3`), **Copies** (`1–100`), and **Page Range** (`All pages` or custom e.g. `1-3, 5`).
4. Review the live server-calculated **Price Breakdown** and click **Review & Proceed to Demo Payment**.
5. Choose a demo channel (`Demo Gateway`, `Demo UPI`, or `Demo Card`) and click **Pay Now (Demo Success)** (or test **Simulate Failure** / **Cancel Order** — failed/cancelled orders create zero print jobs).
6. After successful Demo Payment, the screen displays the Order ID, Demo Transaction ID, Print Job ID, and auto-polls live print status.

### B. Shop Owner & Staff Dashboard
1. Sign in at `http://localhost:5173/login` as a `SHOP_OWNER` or `STAFF` user.
2. Manage:
   - **Overview**: Daily/total orders, pending/completed/failed print jobs, demo revenue, online agents.
   - **Orders**: Searchable order and payment history.
   - **Print Queue**: Filter by status, inspect status logs, retry `FAILED` / `NEEDS_MANUAL_CHECK` jobs, cancel `QUEUED` jobs, or manually mark `SUBMITTED_TO_SPOOLER` jobs as `COMPLETED`.
   - **Printers & Agents**: Register Windows PCs, download `config.yaml`, and enable/disable agents.
   - **Pricing** *(Owner only)*: Configure per-page rates, surcharges, handling fees, and minimum order amount.
   - **Settings, QR & Staff** *(Owner only)*: Download Shop QR PNG, update shop capabilities, add/toggle staff accounts, and change password.

### C. Super Admin Console
1. Sign in at `http://localhost:5173/login` with your `SUPER_ADMIN` credentials (`admin@smartprint.com` / `AdminPass123!` on fresh setups).
2. Open `http://localhost:5173/admin` to inspect system overview metrics, activate/deactivate shops, update subscriptions, remove shops (with `force=true` refund-pending confirmation if active paid jobs exist), inspect all print agents, review failed jobs and audit logs, and run expired-PDF retention cleanup.

---

## 5. Automated Testing & Troubleshooting

### Run All Automated Tests
From the project root:
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests print-agent\tests\test_agent_e2e.py -v
.\print-agent\.venv\Scripts\python.exe -m pytest print-agent\tests\test_agent_unit.py -v
cd frontend; npm.cmd run build
```

### Common Troubleshooting
- **Database connection failed during `setup.bat` / `start.bat`:**
  Verify PostgreSQL 16 is running on port `5432` and `DATABASE_URL` in `.env` has the correct PostgreSQL username/password.
- **Port `8000` or `5173` already in use:**
  Run `stop.bat` to stop existing SmartPrint processes, or close the conflicting application using that port.
- **Print Agent logs `401` / `403` authentication errors:**
  Ensure `print-agent\config.yaml` matches an active device registered in **Shop Dashboard → Printers & Agents**, and `backend_url` points to `http://127.0.0.1:8000/api/v1` for local development.
- **Check logs:**
  - Print Agent log: `print-agent\logs\print_agent.log`
  - Headless service logs (when run with `--headless`): `logs\backend.out.log`, `logs\backend.err.log`, `logs\frontend.out.log`, `logs\agent.out.log`
