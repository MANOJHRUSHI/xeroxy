import fitz
from sqlalchemy import func, select

from app.db.session import get_session_factory
from app.models.job import Order, PrintJob
from app.models.payment import Payment


def _make_sample_pdf(num_pages: int) -> bytes:
    doc = fitz.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Demo Payment Test Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def _setup_shop_and_upload(client):
    shop = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "DemoPay Print Shop",
            "owner_name": "Arjun",
            "mobile": "9876500000",
            "email": "demopay_shop@example.com",
            "address": "MG Road",
            "password": "ShopPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    shop_code = shop["shop_code"]

    upload = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("notes.pdf", _make_sample_pdf(4), "application/pdf")},
    ).json()
    return shop_code, upload


def _create_order(client, shop_code: str, upload: dict):
    resp = client.post(
        f"/api/v1/customer/shops/{shop_code}/orders",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "1-3",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 2,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_successful_demo_payment_creates_single_queued_job(client):
    shop_code, upload = _setup_shop_and_upload(client)
    order = _create_order(client, shop_code, upload)

    assert order["order_status"] == "PENDING_PAYMENT"
    assert order["payment_status"] == "PENDING"
    assert order["payment_mode"] == "DEMO"
    # 3 pages * 2 copies * 2.00 = 12.00
    assert order["amount"] == "12.00"

    # Before payment, customer sees no print job yet
    pre_status = client.get(
        f"/api/v1/customer/orders/{order['order_code']}",
        params={"order_access_token": order["order_access_token"]},
    )
    assert pre_status.status_code == 200
    assert pre_status.json()["print_job_created"] is False
    assert pre_status.json()["payment_status"] == "PENDING"

    pay = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
            "expected_amount": "12.00",
            "payment_method": "DEMO_GATEWAY",
            "simulate_outcome": "SUCCESS",
        },
    )
    assert pay.status_code == 200, pay.text
    paid = pay.json()
    assert paid["payment_status"] == "SUCCESS"
    assert paid["payment_mode"] == "DEMO"
    assert paid["transaction_id"].startswith("DEMO-TXN-")
    assert paid["order_status"] == "PAID"
    assert paid["print_job_created"] is True
    assert paid["job_status"] == "QUEUED"
    assert paid["job_code"].startswith("JOB-")

    # Customer can view payment and print-job status
    post_status = client.get(
        f"/api/v1/customer/orders/{order['order_code']}",
        headers={"X-Order-Token": order["order_access_token"]},
    )
    assert post_status.status_code == 200
    status_data = post_status.json()
    assert status_data["payment_status"] == "SUCCESS"
    assert status_data["transaction_id"] == paid["transaction_id"]
    assert status_data["print_job_created"] is True
    assert status_data["job_code"] == paid["job_code"]
    assert status_data["job_status"] == "QUEUED"

    # Repeated payment request must NOT create a duplicate print job
    duplicate = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
            "expected_amount": "12.00",
        },
    )
    assert duplicate.status_code == 409

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        job_count = db.scalar(select(func.count(PrintJob.id)))
        pay_count = db.scalar(select(func.count(Payment.payment_id)))
        assert job_count == 1
        assert pay_count == 1


def test_cancelled_demo_payment_creates_no_print_job(client):
    shop_code, upload = _setup_shop_and_upload(client)
    order = _create_order(client, shop_code, upload)

    cancel = client.post(
        "/api/v1/payments/demo/cancel",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
            "reason": "Customer clicked Cancel Order",
        },
    )
    assert cancel.status_code == 200, cancel.text
    data = cancel.json()
    assert data["payment_status"] == "CANCELLED"
    assert data["order_status"] == "CANCELLED"
    assert data["print_job_created"] is False
    assert data["job_code"] is None

    # Cannot pay after cancellation
    pay_after_cancel = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
        },
    )
    assert pay_after_cancel.status_code == 409

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        assert db.scalar(select(func.count(PrintJob.id))) == 0


def test_failed_demo_payment_creates_no_print_job(client):
    shop_code, upload = _setup_shop_and_upload(client)
    order = _create_order(client, shop_code, upload)

    fail = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
            "expected_amount": "12.00",
            "simulate_outcome": "FAILED",
        },
    )
    assert fail.status_code == 200, fail.text
    data = fail.json()
    assert data["payment_status"] == "FAILED"
    assert data["order_status"] == "FAILED"
    assert data["print_job_created"] is False
    assert data["job_code"] is None

    status_resp = client.get(
        f"/api/v1/customer/orders/{order['order_code']}",
        params={"order_access_token": order["order_access_token"]},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["payment_status"] == "FAILED"
    assert status_resp.json()["print_job_created"] is False

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        assert db.scalar(select(func.count(PrintJob.id))) == 0


def test_backend_validates_amount_before_confirming_demo_payment(client):
    shop_code, upload = _setup_shop_and_upload(client)
    order = _create_order(client, shop_code, upload)

    # Tampered amount from frontend must be rejected
    bad_amount = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
            "expected_amount": "1.00",
        },
    )
    assert bad_amount.status_code == 400

    # Also verify tampered Order.total_amount in DB fails backend recomputation check
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db_order = db.scalar(select(Order).where(Order.order_code == order["order_code"]))
        db_order.total_amount = 1
        db.commit()

    mismatch = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
        },
    )
    assert mismatch.status_code == 400

    with SessionLocal() as db:
        assert db.scalar(select(func.count(PrintJob.id))) == 0


def test_expired_or_deleted_upload_blocked_on_order_create_and_payment(client):
    from datetime import datetime, timedelta, timezone
    import uuid
    from app.models.job import PrintJobItem

    # 1. Expired upload cannot create a new order
    shop_code, upload_expired = _setup_shop_and_upload(client)
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        item = db.scalar(select(PrintJobItem).where(PrintJobItem.id == uuid.UUID(upload_expired["upload_id"])))
        item.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()

    create_resp = client.post(
        f"/api/v1/customer/shops/{shop_code}/orders",
        json={
            "upload_id": upload_expired["upload_id"],
            "upload_token": upload_expired["upload_token"],
            "page_range_spec": "ALL",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    )
    assert create_resp.status_code == 410
    assert "re-upload" in create_resp.json()["detail"].lower()

    # 2. Upload that expires or gets file_deleted_at before confirm_payment returns 410
    upload_2 = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("doc2.pdf", _make_sample_pdf(3), "application/pdf")},
    ).json()
    order_2 = _create_order(client, shop_code, upload_2)

    with SessionLocal() as db:
        item_2 = db.scalar(select(PrintJobItem).where(PrintJobItem.id == uuid.UUID(upload_2["upload_id"])))
        item_2.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    pay_expired = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order_2["order_code"],
            "order_access_token": order_2["order_access_token"],
            "expected_amount": "12.00",
        },
    )
    assert pay_expired.status_code == 410
    assert "re-upload" in pay_expired.json()["detail"].lower()

    # 3. Also block when file_deleted_at is set even if expires_at is in the future
    upload_3 = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("doc3.pdf", _make_sample_pdf(3), "application/pdf")},
    ).json()
    order_3 = _create_order(client, shop_code, upload_3)
    with SessionLocal() as db:
        item_3 = db.scalar(select(PrintJobItem).where(PrintJobItem.id == uuid.UUID(upload_3["upload_id"])))
        item_3.file_deleted_at = datetime.now(timezone.utc)
        db.commit()

    pay_deleted = client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order_3["order_code"],
            "order_access_token": order_3["order_access_token"],
            "expected_amount": "12.00",
        },
    )
    assert pay_deleted.status_code == 410


def test_order_status_prefers_header_and_access_logs_redact_query_token(client, caplog):
    import logging

    shop_code, upload = _setup_shop_and_upload(client)
    order = _create_order(client, shop_code, upload)
    token = order["order_access_token"]
    order_code = order["order_code"]

    # 1. X-Order-Token header succeeds
    by_x_header = client.get(
        f"/api/v1/customer/orders/{order_code}",
        headers={"X-Order-Token": token},
    )
    assert by_x_header.status_code == 200
    assert by_x_header.json()["order_code"] == order_code

    # 2. Authorization Bearer header with order access token also succeeds
    by_bearer = client.get(
        f"/api/v1/customer/orders/{order_code}",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert by_bearer.status_code == 200
    assert by_bearer.json()["order_code"] == order_code

    # 3. Deprecated query param fallback still works, and logs redact the token
    with caplog.at_level(logging.INFO):
        by_query = client.get(
            f"/api/v1/customer/orders/{order_code}",
            params={"order_access_token": token},
        )
        assert by_query.status_code == 200

        uvicorn_access = logging.getLogger("uvicorn.access")
        uvicorn_access.info(
            '%s - "%s" %d',
            "127.0.0.1:1234",
            f"GET /api/v1/customer/orders/{order_code}?order_access_token={token} HTTP/1.1",
            200,
        )

    full_logs = "\n".join(rec.getMessage() for rec in caplog.records)
    assert token not in full_logs
    assert "order_access_token=[REDACTED]" in full_logs
