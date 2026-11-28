# Setup Guide

## Prerequisites
- Python 3.12 (`backend/.venv` and `print-agent/.venv`)
- PostgreSQL 16 (`C:\Users\LENOVO\AppData\Local\Programs\PostgreSQL\16`, database `smartprint`)
- Node.js 20+ (`npm.cmd`)

## Environment Configuration
Copy `.env.example` to `.env` at the repository root and set a strong `JWT_SECRET_KEY`, `DATABASE_URL`, and `FRONTEND_BASE_URL` (set `FRONTEND_BASE_URL` to your LAN/production domain before generating QR codes for mobile scanning).

## Creating a Super Admin User
```powershell
cd c:\Users\LENOVO\Desktop\xerox\backend
.\.venv\Scripts\python.exe -c "from app.db.session import get_session_factory; from app.models.user import User; from app.models.enums import UserRole; from app.core.security import hash_password; db=get_session_factory()(); db.add(User(email='admin@smartprint.local', mobile='9999999999', full_name='Super Admin', password_hash=hash_password('AdminPass123!'), role=UserRole.SUPER_ADMIN, is_active=True)); db.commit(); print('Created super admin')"
```

## Starting Services
1. Database: `.\scripts\db-start.ps1`
2. Backend: `.\backend\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8000` (from `backend/`)
3. Frontend: `npm.cmd run dev -- --host 0.0.0.0 --port 5173` (from `frontend/`)
4. Print Agent: `.\.venv\Scripts\python.exe -m agent.main --config config.yaml --test-mode` (from `print-agent/`)
