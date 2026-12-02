"""Standard-library helper to initialize or update .env safely during setup.bat."""
import argparse
from pathlib import Path
import re
import secrets
import shutil
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
ENV_EXAMPLE = ROOT_DIR / ".env.example"
ENV_FILE = ROOT_DIR / ".env"


def ensure_env_file() -> None:
    if ENV_FILE.exists():
        print("[env] Existing .env found; preserving configuration.")
        return
    if not ENV_EXAMPLE.exists():
        print("[env] ERROR: .env.example not found.", file=sys.stderr)
        sys.exit(1)

    shutil.copyfile(ENV_EXAMPLE, ENV_FILE)
    content = ENV_FILE.read_text(encoding="utf-8")
    new_secret = secrets.token_urlsafe(36)
    content = re.sub(
        r"^JWT_SECRET_KEY=.*$",
        f"JWT_SECRET_KEY={new_secret}",
        content,
        flags=re.MULTILINE,
    )
    ENV_FILE.write_text(content, encoding="utf-8")
    print("[env] Created .env from .env.example with a fresh JWT_SECRET_KEY.")


def update_database_url(password: str, user: str = "postgres", host: str = "localhost", port: int = 5432, db: str = "smartprint") -> None:
    if not ENV_FILE.exists():
        ensure_env_file()
    from urllib.parse import quote_plus

    safe_user = quote_plus(user)
    safe_pass = quote_plus(password)
    new_url = f"postgresql+psycopg://{safe_user}:{safe_pass}@{host}:{port}/{db}"
    content = ENV_FILE.read_text(encoding="utf-8")
    if re.search(r"^DATABASE_URL=.*$", content, flags=re.MULTILINE):
        content = re.sub(r"^DATABASE_URL=.*$", f"DATABASE_URL={new_url}", content, flags=re.MULTILINE)
    else:
        content += f"\nDATABASE_URL={new_url}\n"
    ENV_FILE.write_text(content, encoding="utf-8")
    print(f"[env] Updated DATABASE_URL in .env for {user}@{host}:{port}/{db}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Configure SmartPrint .env")
    parser.add_argument("--init", action="store_true", help="Create .env from .env.example if missing")
    parser.add_argument("--set-db-password", type=str, default=None, help="Update PostgreSQL password in .env")
    parser.add_argument("--set-db-password-env", type=str, default=None, help="Env var holding PostgreSQL password")
    parser.add_argument("--db-user", type=str, default="postgres")
    parser.add_argument("--db-host", type=str, default="localhost")
    parser.add_argument("--db-port", type=int, default=5432)
    parser.add_argument("--db-name", type=str, default="smartprint")
    args = parser.parse_args()

    if args.init or (args.set_db_password is None and args.set_db_password_env is None):
        ensure_env_file()
    pw = args.set_db_password
    if args.set_db_password_env:
        import os
        pw = os.environ.get(args.set_db_password_env, "")
    if pw is not None:
        update_database_url(
            password=pw,
            user=args.db_user,
            host=args.db_host,
            port=args.db_port,
            db=args.db_name,
        )


if __name__ == "__main__":
    main()
