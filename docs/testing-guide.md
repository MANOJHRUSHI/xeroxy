# Testing Guide (Complete)

## 1. Backend & End-to-End Print Agent Simulation Tests
Run from `c:\Users\LENOVO\Desktop\xerox`:
```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend\tests print-agent\tests\test_agent_e2e.py -v
```

## 2. Print Agent Unit & Windows Spooler Tests
```powershell
.\print-agent\.venv\Scripts\python.exe -m pytest print-agent\tests\test_agent_unit.py -v
```

## 3. Frontend Production Build Check
```powershell
cd c:\Users\LENOVO\Desktop\xerox\frontend
npm.cmd run build
```

## Coverage Summary
- **Phase 1**: Customer/Owner/Staff/Admin auth, refresh tokens, password change, RBAC denial, cross-shop isolation.
- **Phase 2**: Shop registration (`SHOP1001+`), configurable QR target URL, PNG QR download.
- **Phase 3**: PDF signature & PyMuPDF validation, empty/corrupt/non-PDF rejection, page counts, range validation, authoritative server pricing & minimum order enforcement.
- **Phase 4**: Demo Payment `SUCCESS` creates single `QUEUED` job, `CANCELLED` & `FAILED` create zero jobs, duplicate payment protection (`409 Conflict`), backend amount validation.
- **Phase 5**: Device auth, atomic job claiming (`204` on second device), download token isolation, retry cap (`MAX_RETRIES=3`), honest `SUBMITTED_TO_SPOOLER` → manual `COMPLETED`, expired PDF retention cleanup.
- **Phase 6 & 7**: Full ASGI + `SimulatedPrinterBackend` cycle, PyMuPDF rendering, Windows `win32print` enumeration & mocked `win32ui` GDI/`DEVMODE` pipeline.
- **Phase 8 & 9**: Owner dashboard metrics/orders API, Super Admin overview/devices/subscriptions/audit logs API, React + Vite production bundle build.
