from datetime import datetime, timedelta, timezone
from pathlib import Path
import uuid
import fitz
from sqlalchemy import select

from app.db.session import get_session_factory
from app.models.job import PrintJob, PrintJobItem
from app.services.retention_service import cleanup_expired_files


def _make_sample_pdf(num_pages: int) -> bytes:
    doc = fitz.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Queue Test Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def _register_shop_and_paid_job(client, *, email: str):
    shop = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Queue Shop",
            "owner_name": "Owner",
            "mobile": "9876543210",
            "email": email,
            "address": "Tech Street",
            "password": "ShopPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    shop_code = shop["shop_code"]
    owner_token = shop["access_token"]

    upload = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("queue_doc.pdf", _make_sample_pdf(3), "application/pdf")},
    ).json()

    order = client.post(
        f"/api/v1/customer/shops/{shop_code}/orders",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "1-3",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    ).json()

    pay = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
        },
    ).json()
    return owner_token, shop_code, pay["job_id"], pay["job_code"]


def _register_device(client, owner_token: str, name: str):
    resp = client.post(
        "/api/v1/agent/devices/register",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": name, "selected_printer": "HP LaserJet Pro"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_agent_auth_claim_locking_and_duplicate_print_prevention(client):
    owner_token, shop_code, job_id, job_code = _register_shop_and_paid_job(
        client, email="queue_owner1@example.com"
    )
    dev1 = _register_device(client, owner_token, "Shop PC 1")
    dev2 = _register_device(client, owner_token, "Shop PC 2")

    # Bad token rejected
    bad_hb = client.post(
        "/api/v1/agent/heartbeat",
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": "wrong-token"},
        json={"selected_printer": "HP"},
    )
    assert bad_hb.status_code == 401

    # Valid heartbeat
    ok_hb = client.post(
        "/api/v1/agent/heartbeat",
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]},
        json={"selected_printer": "HP LaserJet Pro", "printers": ["HP LaserJet Pro", "Microsoft Print to PDF"]},
    )
    assert ok_hb.status_code == 200
    assert ok_hb.json()["status"] == "ONLINE"

    # Device 1 claims the job
    claim1 = client.post(
        "/api/v1/agent/jobs/claim",
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]},
    )
    assert claim1.status_code == 200, claim1.text
    claimed = claim1.json()
    assert claimed["job_code"] == job_code
    assert claimed["status"] == "PROCESSING"
    item = claimed["items"][0]

    # Device 2 polling immediately gets 204 No Content (cannot claim same job!)
    claim2 = client.post(
        "/api/v1/agent/jobs/claim",
        headers={"X-Device-Code": dev2["device_code"], "X-Device-Token": dev2["device_token"]},
    )
    assert claim2.status_code == 204

    # Device 2 cannot download Device 1's claimed PDF even with the download_token
    steal_dl = client.get(
        f"/api/v1/agent/jobs/{job_id}/items/{item['item_id']}/download",
        params={"download_token": item["download_token"]},
        headers={"X-Device-Code": dev2["device_code"], "X-Device-Token": dev2["device_token"]},
    )
    assert steal_dl.status_code == 403

    # Device 1 downloads valid PDF
    dl = client.get(
        f"/api/v1/agent/jobs/{job_id}/items/{item['item_id']}/download",
        params={"download_token": item["download_token"]},
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]},
    )
    assert dl.status_code == 200
    assert dl.content.startswith(b"%PDF-")

    # Device 1 reports honest SUBMITTED_TO_SPOOLER status
    spool = client.post(
        f"/api/v1/agent/jobs/{job_id}/status",
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]},
        json={"status": "SUBMITTED_TO_SPOOLER", "message": "Sent 3 pages to Windows Print Spooler"},
    )
    assert spool.status_code == 200
    assert spool.json()["status"] == "SUBMITTED_TO_SPOOLER"

    # Owner confirms physical completion manually
    manual = client.patch(
        f"/api/v1/owner/jobs/{job_id}/status",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"status": "COMPLETED", "message": "Confirmed printed on counter"},
    )
    assert manual.status_code == 200
    detail = manual.json()
    assert detail["status"] == "COMPLETED"
    assert len(detail["logs"]) >= 3

    # Completed job cannot be re-claimed or re-updated by agent
    reclaim = client.post(
        "/api/v1/agent/jobs/claim",
        headers={"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]},
    )
    assert reclaim.status_code == 204


def test_retry_handling_and_max_retries(client):
    owner_token, _, job_id, _ = _register_shop_and_paid_job(
        client, email="queue_retry@example.com"
    )
    dev = _register_device(client, owner_token, "Retry PC")
    headers = {"X-Device-Code": dev["device_code"], "X-Device-Token": dev["device_token"]}

    for expected_retry in (1, 2, 3):
        claim = client.post("/api/v1/agent/jobs/claim", headers=headers)
        assert claim.status_code == 200
        fail = client.post(
            f"/api/v1/agent/jobs/{job_id}/status",
            headers=headers,
            json={
                "status": "FAILED",
                "failure_reason": "Spooler busy",
                "retry_requested": True,
            },
        )
        assert fail.status_code == 200
        assert fail.json()["status"] == "QUEUED"
        assert fail.json()["retry_count"] == expected_retry

    # 4th failure exceeds MAX_RETRIES=3 -> stays FAILED
    claim4 = client.post("/api/v1/agent/jobs/claim", headers=headers)
    assert claim4.status_code == 200
    fail4 = client.post(
        f"/api/v1/agent/jobs/{job_id}/status",
        headers=headers,
        json={
            "status": "FAILED",
            "failure_reason": "Printer offline",
            "retry_requested": True,
        },
    )
    assert fail4.status_code == 200
    assert fail4.json()["status"] == "FAILED"


def test_file_retention_cleanup_deletes_expired_pdfs(client):
    owner_token, _, job_id, _ = _register_shop_and_paid_job(client, email="retention@example.com")

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        item = db.scalar(select(PrintJobItem).where(PrintJobItem.print_job_id == uuid.UUID(job_id)))
        assert item is not None
        pdf_path = Path(item.storage_path)
        assert pdf_path.exists()

        # Simulate expiration in the past while job is still QUEUED
        item.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

        skipped = cleanup_expired_files(db)
        assert skipped.expired_items_cleaned == 0
        assert pdf_path.exists()

        # Once job moves to COMPLETED, expired file is deleted
        job = db.scalar(select(PrintJob).where(PrintJob.id == uuid.UUID(job_id)))
        from app.models.enums import JobStatus

        job.status = JobStatus.COMPLETED
        db.commit()

        result = cleanup_expired_files(db)
        assert result.expired_items_cleaned == 1
        assert result.freed_bytes > 0
        assert not pdf_path.exists()

        db.refresh(item)
        assert item.file_deleted_at is not None


def test_manual_requeue_enforces_retry_cap(client):
    owner_token, _, job_id, _ = _register_shop_and_paid_job(
        client, email="manual_cap@example.com"
    )
    dev = _register_device(client, owner_token, "Cap PC")
    dev_headers = {"X-Device-Code": dev["device_code"], "X-Device-Token": dev["device_token"]}
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # Exhaust automatic retries (retry_count -> 3, status -> FAILED)
    for _ in range(4):
        claim = client.post("/api/v1/agent/jobs/claim", headers=dev_headers)
        assert claim.status_code == 200
        fail = client.post(
            f"/api/v1/agent/jobs/{job_id}/status",
            headers=dev_headers,
            json={"status": "FAILED", "failure_reason": "Jam", "retry_requested": True},
        )
        assert fail.status_code == 200

    # Owner can manually requeue up to MAX_MANUAL_RETRIES=5 (retries 4 and 5)
    for expected_retry in (4, 5):
        requeue = client.patch(
            f"/api/v1/owner/jobs/{job_id}/status",
            headers=owner_headers,
            json={"status": "QUEUED", "message": "Retry from counter"},
        )
        assert requeue.status_code == 200, requeue.text
        assert requeue.json()["retry_count"] == expected_retry

        claim = client.post("/api/v1/agent/jobs/claim", headers=dev_headers)
        assert claim.status_code == 200
        fail = client.post(
            f"/api/v1/agent/jobs/{job_id}/status",
            headers=dev_headers,
            json={"status": "FAILED", "failure_reason": "Still failing", "retry_requested": True},
        )
        assert fail.status_code == 200
        assert fail.json()["status"] == "FAILED"

    # Above MAX_MANUAL_RETRIES=5, manual requeue is blocked with 400
    blocked = client.patch(
        f"/api/v1/owner/jobs/{job_id}/status",
        headers=owner_headers,
        json={"status": "QUEUED", "message": "Should be blocked"},
    )
    assert blocked.status_code == 400
    assert "maximum retry limit" in blocked.json()["detail"].lower()


def test_agent_renew_lock_extends_lock_and_rejects_non_owner(client):
    owner_token, _, job_id, _ = _register_shop_and_paid_job(
        client, email="renew_lock@example.com"
    )
    dev1 = _register_device(client, owner_token, "Lock Holder")
    dev2 = _register_device(client, owner_token, "Lock Thief")
    h1 = {"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]}
    h2 = {"X-Device-Code": dev2["device_code"], "X-Device-Token": dev2["device_token"]}

    claim = client.post("/api/v1/agent/jobs/claim", headers=h1)
    assert claim.status_code == 200

    # Non-owner device cannot renew lock
    steal = client.post(f"/api/v1/agent/jobs/{job_id}/renew-lock", headers=h2)
    assert steal.status_code == 403

    # Shrink remaining lock window and verify renew-lock extends it back out by LOCK_DURATION_MINUTES
    SessionLocal = get_session_factory()
    near_expiry = datetime.now(timezone.utc) + timedelta(seconds=20)
    with SessionLocal() as db:
        job = db.scalar(select(PrintJob).where(PrintJob.id == uuid.UUID(job_id)))
        job.lock_expires_at = near_expiry
        db.commit()

    renewed = client.post(f"/api/v1/agent/jobs/{job_id}/renew-lock", headers=h1)
    assert renewed.status_code == 200, renewed.text
    body = renewed.json()
    assert body["status"] == "PROCESSING"
    new_exp = datetime.fromisoformat(body["lock_expires_at"])
    if new_exp.tzinfo is None:
        new_exp = new_exp.replace(tzinfo=timezone.utc)
    assert new_exp > near_expiry + timedelta(minutes=4)

    # Expired lock cannot be renewed
    with SessionLocal() as db:
        job = db.scalar(select(PrintJob).where(PrintJob.id == uuid.UUID(job_id)))
        job.lock_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
        db.commit()

    expired = client.post(f"/api/v1/agent/jobs/{job_id}/renew-lock", headers=h1)
    assert expired.status_code == 409


def test_spooler_complete_endpoints_and_auto_complete_sweeper(client, monkeypatch):
    from app.core.config import get_settings

    # 1. Agent /complete endpoint moves SUBMITTED_TO_SPOOLER -> COMPLETED (and rejects non-owner)
    owner_token, _, job1_id, _ = _register_shop_and_paid_job(client, email="spool_agent@example.com")
    dev1 = _register_device(client, owner_token, "Spool PC 1")
    dev2 = _register_device(client, owner_token, "Spool PC 2")
    h1 = {"X-Device-Code": dev1["device_code"], "X-Device-Token": dev1["device_token"]}
    h2 = {"X-Device-Code": dev2["device_code"], "X-Device-Token": dev2["device_token"]}

    assert client.post("/api/v1/agent/jobs/claim", headers=h1).status_code == 200
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job1_id}/status",
            headers=h1,
            json={"status": "SUBMITTED_TO_SPOOLER", "message": "Sent to printer"},
        ).status_code
        == 200
    )
    assert client.post(f"/api/v1/agent/jobs/{job1_id}/complete", headers=h2).status_code == 403
    comp1 = client.post(f"/api/v1/agent/jobs/{job1_id}/complete", headers=h1)
    assert comp1.status_code == 200, comp1.text
    assert comp1.json()["status"] == "COMPLETED"

    # 2. Owner /complete endpoint moves SUBMITTED_TO_SPOOLER -> COMPLETED
    owner2_token, _, job2_id, _ = _register_shop_and_paid_job(client, email="spool_owner@example.com")
    dev_owner = _register_device(client, owner2_token, "Spool PC Owner")
    ho = {"X-Device-Code": dev_owner["device_code"], "X-Device-Token": dev_owner["device_token"]}
    assert client.post("/api/v1/agent/jobs/claim", headers=ho).status_code == 200
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job2_id}/status",
            headers=ho,
            json={"status": "SUBMITTED_TO_SPOOLER", "message": "Sent to printer"},
        ).status_code
        == 200
    )
    comp2 = client.post(
        f"/api/v1/owner/jobs/{job2_id}/complete",
        headers={"Authorization": f"Bearer {owner2_token}"},
    )
    assert comp2.status_code == 200, comp2.text
    assert comp2.json()["status"] == "COMPLETED"

    # 3. Sweeper auto-completes SUBMITTED_TO_SPOOLER jobs older than SPOOLER_AUTO_COMPLETE_MINUTES
    owner3_token, _, job3_id, _ = _register_shop_and_paid_job(client, email="spool_sweep@example.com")
    dev_sweep = _register_device(client, owner3_token, "Spool Sweep PC")
    hs = {"X-Device-Code": dev_sweep["device_code"], "X-Device-Token": dev_sweep["device_token"]}
    assert client.post("/api/v1/agent/jobs/claim", headers=hs).status_code == 200
    assert (
        client.post(
            f"/api/v1/agent/jobs/{job3_id}/status",
            headers=hs,
            json={"status": "SUBMITTED_TO_SPOOLER", "message": "Stuck in spooler"},
        ).status_code
        == 200
    )

    monkeypatch.setenv("SPOOLER_AUTO_COMPLETE_MINUTES", "10")
    get_settings.cache_clear()
    SessionLocal = get_session_factory()
    try:
        with SessionLocal() as db:
            job3 = db.scalar(select(PrintJob).where(PrintJob.id == uuid.UUID(job3_id)))
            job3.updated_at = datetime.now(timezone.utc) - timedelta(minutes=11)
            db.commit()

        jobs_list = client.get(
            "/api/v1/owner/jobs",
            headers={"Authorization": f"Bearer {owner3_token}"},
        )
        assert jobs_list.status_code == 200
        assert jobs_list.json()[0]["status"] == "COMPLETED"
        assert any(log["actor_id"] == "SPOOLER_SWEEPER" for log in jobs_list.json()[0]["logs"])
    finally:
        get_settings.cache_clear()
