import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

import fitz
from fastapi.testclient import TestClient
import httpx
import pytest
import uvicorn

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
AGENT_DIR = ROOT_DIR / "print-agent"
for p in (str(BACKEND_DIR), str(AGENT_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from agent.api_client import BackendApiClient
from agent.config import AgentConfig
from agent.main import run_single_cycle
from agent.printer_manager import build_printer_backend
from agent.status_reporter import StatusReporter


def _make_pdf(pages: int) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Print Agent E2E Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


@pytest.fixture()
def asgi_backend(tmp_path, monkeypatch):
    db_file = tmp_path / "agent_e2e.db"
    storage_dir = tmp_path / "backend_storage"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("FRONTEND_BASE_URL", "https://print.example.com")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")

    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.session import get_engine, reset_db_engine
    import app.models  # noqa: F401
    from app.main import create_app

    get_settings.cache_clear()
    reset_db_engine()
    Base.metadata.create_all(bind=get_engine())
    app = create_app()

    with TestClient(app, base_url="http://testserver/api/v1") as client:
        yield client

    reset_db_engine()
    get_settings.cache_clear()


def test_agent_end_to_end_with_simulated_printer(asgi_backend, tmp_path):
    # 1. Owner registers shop and device
    shop = asgi_backend.post(
        "/auth/register-shop",
        json={
            "shop_name": "Agent E2E Shop",
            "owner_name": "Suresh",
            "mobile": "9876543210",
            "email": "agent_e2e@example.com",
            "address": "Library Gate",
            "password": "OwnerPassword123!",
            "supports_a3": True,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    owner_token = shop["access_token"]
    shop_code = shop["shop_code"]

    dev = asgi_backend.post(
        "/agent/devices/register",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "Counter Windows PC", "selected_printer": "Simulated Virtual Printer"},
    ).json()

    # 2. Customer uploads 4-page PDF, creates order for pages "2-3", 2 copies, and pays via Demo Payment
    upload = asgi_backend.post(
        f"/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("report.pdf", _make_pdf(4), "application/pdf")},
    ).json()

    order = asgi_backend.post(
        f"/customer/shops/{shop_code}/orders",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "2-3",
            "color_mode": "COLOR",
            "duplex_mode": "DOUBLE",
            "paper_size": "A4",
            "copies": 2,
        },
    ).json()

    pay = asgi_backend.post(
        "/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
        },
    ).json()
    job_code = pay["job_code"]
    job_id = pay["job_id"]

    # 3. Print Agent runs one cycle in simulated test mode against the live ASGI backend
    cfg = AgentConfig(
        backend_url="http://testserver/api/v1",
        device_code=dev["device_code"],
        device_token=dev["device_token"],
        default_printer="Simulated Virtual Printer",
        download_dir=tmp_path / "agent_downloads",
        log_dir=tmp_path / "agent_logs",
        simulated_output_dir=tmp_path / "simulated_prints",
        test_mode=True,
        render_dpi=150,
    )
    cfg.ensure_directories()

    api = BackendApiClient(cfg, client=asgi_backend)
    printer = build_printer_backend(cfg.test_mode, cfg.simulated_output_dir)
    reporter = StatusReporter(api)

    processed = run_single_cycle(
        config=cfg,
        api=api,
        printer=printer,
        reporter=reporter,
        send_heartbeat=True,
    )
    assert processed is True

    # 4. Verify simulated output files (2 selected pages rendered as PNG + receipt.json)
    sim_dir = cfg.simulated_output_dir / job_code
    assert (sim_dir / "page_1.png").exists()
    assert (sim_dir / "page_2.png").exists()
    assert not (sim_dir / "page_3.png").exists()
    receipt = json.loads((sim_dir / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["pages_per_copy"] == 2
    assert receipt["copies"] == 2
    assert receipt["color_mode"] == "COLOR"
    assert receipt["duplex_mode"] == "DOUBLE"

    # Temporary downloaded PDF should be cleaned up from agent download_dir
    assert list(cfg.download_dir.glob("*.pdf")) == []

    # 5. Verify backend job status updated to SUBMITTED_TO_SPOOLER and device is ONLINE
    job_detail = asgi_backend.get(
        f"/owner/jobs/{job_id}",
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()
    assert job_detail["status"] == "SUBMITTED_TO_SPOOLER"

    devices = asgi_backend.get(
        "/owner/devices",
        headers={"Authorization": f"Bearer {owner_token}"},
    ).json()
    assert devices[0]["status"] == "ONLINE"


def test_live_http_uvicorn_and_print_agent_cli_workflow(tmp_path, monkeypatch):
    """End-to-end test over real TCP HTTP between Uvicorn and the print-agent CLI subprocess."""
    db_file = tmp_path / "live_http.db"
    storage_dir = tmp_path / "live_storage"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    monkeypatch.setenv("STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    monkeypatch.setenv("FRONTEND_BASE_URL", "http://127.0.0.1:5173")
    monkeypatch.setenv("JWT_SECRET_KEY", "test-secret-key-at-least-32-characters-long")

    from app.core.config import get_settings
    from app.db.base import Base
    from app.db.session import get_engine, reset_db_engine
    import app.models  # noqa: F401
    from app.main import create_app

    get_settings.cache_clear()
    reset_db_engine()
    Base.metadata.create_all(bind=get_engine())
    app = create_app()

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()

    server = uvicorn.Server(uvicorn.Config(app=app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    base_url = f"http://127.0.0.1:{port}/api/v1"
    for _ in range(40):
        try:
            r = httpx.get(f"http://127.0.0.1:{port}/health", timeout=1.0)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.15)

    try:
        with httpx.Client(base_url=base_url, timeout=10.0) as http:
            shop = http.post(
                "/auth/register-shop",
                json={
                    "shop_name": "Live HTTP Shop",
                    "owner_name": "Manoj",
                    "mobile": "9876543210",
                    "email": "livehttp@example.com",
                    "address": "Main Road",
                    "password": "OwnerPassword123!",
                    "supports_a3": False,
                    "supports_color": True,
                    "supports_duplex": True,
                },
            ).json()
            owner_token = shop["access_token"]
            shop_code = shop["shop_code"]

            dev = http.post(
                "/agent/devices/register",
                headers={"Authorization": f"Bearer {owner_token}"},
                json={"name": "Live Shop PC", "selected_printer": "Microsoft Print to PDF"},
            ).json()

            upload = http.post(
                f"/customer/shops/{shop_code}/upload-pdf",
                files={"file": ("live.pdf", _make_pdf(2), "application/pdf")},
            ).json()

            order = http.post(
                f"/customer/shops/{shop_code}/orders",
                json={
                    "upload_id": upload["upload_id"],
                    "upload_token": upload["upload_token"],
                    "page_range_spec": "ALL",
                    "color_mode": "BW",
                    "duplex_mode": "SINGLE",
                    "paper_size": "A4",
                    "copies": 1,
                },
            ).json()

            pay = http.post(
                "/payments/demo/pay",
                json={
                    "order_code": order["order_code"],
                    "order_access_token": order["order_access_token"],
                },
            ).json()
            job_code = pay["job_code"]
            job_id = pay["job_id"]

            cfg_path = tmp_path / "config.yaml"
            sim_dir = tmp_path / "sim_prints"
            dl_dir = tmp_path / "agent_dl"
            log_dir = tmp_path / "agent_logs"
            cfg_path.write_text(
                f'backend_url: "{base_url}"\n'
                f'device_code: "{dev["device_code"]}"\n'
                f'device_token: "{dev["device_token"]}"\n'
                f'default_printer: "Microsoft Print to PDF"\n'
                f'download_dir: "{dl_dir.as_posix()}"\n'
                f'log_dir: "{log_dir.as_posix()}"\n'
                f'simulated_output_dir: "{sim_dir.as_posix()}"\n'
                f'test_mode: true\n'
                f'render_dpi: 120\n',
                encoding="utf-8",
            )

            agent_python = ROOT_DIR / "print-agent" / ".venv" / "Scripts" / "python.exe"
            proc = subprocess.run(
                [str(agent_python), "-m", "agent.main", "--config", str(cfg_path), "--test-mode", "--once"],
                cwd=str(ROOT_DIR / "print-agent"),
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert proc.returncode == 0, proc.stderr + proc.stdout

            assert (sim_dir / job_code / "page_1.png").exists()
            assert (sim_dir / job_code / "page_2.png").exists()
            assert (sim_dir / job_code / "receipt.json").exists()

            job_detail = http.get(
                f"/owner/jobs/{job_id}",
                headers={"Authorization": f"Bearer {owner_token}"},
            ).json()
            assert job_detail["status"] == "SUBMITTED_TO_SPOOLER"
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        reset_db_engine()
        get_settings.cache_clear()
