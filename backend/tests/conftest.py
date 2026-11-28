import os
from pathlib import Path
import sys

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest.fixture(scope="session")
def test_storage_dir(tmp_path_factory):
    return tmp_path_factory.mktemp("smartprint_storage")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    db_file = tmp_path / "test_smartprint.db"
    storage_dir = tmp_path / "storage"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("FRONTEND_BASE_URL", "https://print.example.com")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")

    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.session import get_engine, reset_db_engine
    import app.models  # noqa: F401

    get_settings.cache_clear()
    reset_db_engine()

    engine = get_engine()
    Base.metadata.create_all(bind=engine)

    from app.main import create_app

    app = create_app()
    with TestClient(app) as test_client:
        yield test_client

    reset_db_engine()
    get_settings.cache_clear()
