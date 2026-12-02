"""Bootstrap PostgreSQL database and optional initial Super Admin account."""
import argparse
import os
from pathlib import Path
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import psycopg
from psycopg import sql
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.enums import UserRole
from app.models.user import User


def ensure_database_exists() -> None:
    settings = get_settings()
    url = make_url(settings.DATABASE_URL)
    if not url.drivername.startswith("postgresql"):
        print(f"[bootstrap] Non-PostgreSQL DATABASE_URL ({url.drivername}); skipping DB creation.")
        return

    target_db = url.database or "smartprint"
    host = url.host or "localhost"
    port = url.port or 5432
    user = url.username or "postgres"
    password = url.password or ""

    try:
        with psycopg.connect(
            host=host,
            port=port,
            user=user,
            password=password,
            dbname="postgres",
            autocommit=True,
            connect_timeout=5,
        ) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
                exists = cur.fetchone() is not None
                if not exists:
                    cur.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(target_db)))
                    print(f"[bootstrap] Created PostgreSQL database '{target_db}'.")
                else:
                    print(f"[bootstrap] PostgreSQL database '{target_db}' is ready.")
    except psycopg.Error as exc:
        print(
            f"[bootstrap] ERROR: Could not connect to PostgreSQL at {host}:{port} as user '{user}'.\n"
            f"Details: {exc}\n"
            "Verify PostgreSQL is running and DATABASE_URL credentials in .env match your PostgreSQL password.",
            file=sys.stderr,
        )
        sys.exit(1)


def seed_super_admin_if_missing() -> None:
    email = os.getenv("SMARTPRINT_ADMIN_EMAIL", "admin@smartprint.com").strip().lower()
    password = os.getenv("SMARTPRINT_ADMIN_PASSWORD", "AdminPass123!")

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        existing_admin = db.scalar(select(User).where(User.role == UserRole.SUPER_ADMIN))
        if existing_admin:
            print(f"[bootstrap] Super Admin already exists ({existing_admin.email}).")
            return

        existing_email = db.scalar(select(User).where(User.email == email))
        if existing_email:
            print(f"[bootstrap] User with email {email} already exists; skipping Super Admin seed.")
            return

        db.add(
            User(
                email=email,
                mobile="9999999999",
                full_name="Super Admin",
                password_hash=hash_password(password),
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            )
        )
        db.commit()
        print(f"[bootstrap] Seeded initial Super Admin: email={email} password={password}")


def main() -> None:
    parser = argparse.ArgumentParser(description="SmartPrint Database Bootstrap")
    parser.add_argument("--create-db", action="store_true", help="Create database if missing")
    parser.add_argument("--seed-admin", action="store_true", help="Seed default Super Admin if none exists")
    args = parser.parse_args()

    if args.create_db or not args.seed_admin:
        ensure_database_exists()
    if args.seed_admin:
        seed_super_admin_if_missing()


if __name__ == "__main__":
    main()
