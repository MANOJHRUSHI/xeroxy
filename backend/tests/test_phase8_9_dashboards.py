import fitz

from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.enums import UserRole
from app.models.user import User


def _make_pdf(pages: int) -> bytes:
    doc = fitz.open()
    for i in range(pages):
        p = doc.new_page()
        p.insert_text((72, 72), f"Dashboard Test Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def test_owner_and_super_admin_dashboards(client):
    shop = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Metro Xerox",
            "owner_name": "Kiran",
            "mobile": "9876501111",
            "email": "metro@example.com",
            "address": "Station Road",
            "password": "ShopPassword123!",
            "supports_a3": True,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    owner_token = shop["access_token"]
    shop_code = shop["shop_code"]

    # Register a Print Agent device and send heartbeat
    dev = client.post(
        "/api/v1/agent/devices/register",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"name": "Counter PC", "selected_printer": "Canon LBP"},
    ).json()
    client.post(
        "/api/v1/agent/heartbeat",
        headers={"X-Device-Code": dev["device_code"], "X-Device-Token": dev["device_token"]},
        json={"selected_printer": "Canon LBP", "printers": ["Canon LBP"]},
    )

    # Customer places and pays for an order
    upload = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("doc.pdf", _make_pdf(5), "application/pdf")},
    ).json()
    order = client.post(
        f"/api/v1/customer/shops/{shop_code}/orders",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "1-5",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    ).json()
    client.post(
        "/api/v1/payments/demo/pay",
        json={
            "order_code": order["order_code"],
            "order_access_token": order["order_access_token"],
        },
    )

    # Owner dashboard metrics & orders
    dash = client.get("/api/v1/owner/dashboard", headers={"Authorization": f"Bearer {owner_token}"})
    assert dash.status_code == 200
    d = dash.json()
    assert d["total_orders"] == 1
    assert d["pending_print_jobs"] == 1
    assert d["total_revenue"] == "10.00"
    assert d["online_devices"] == 1

    orders = client.get("/api/v1/owner/orders", headers={"Authorization": f"Bearer {owner_token}"})
    assert orders.status_code == 200
    assert len(orders.json()) == 1
    assert orders.json()[0]["payment_mode"] == "DEMO"

    # Super Admin overview, devices, subscription, audit logs
    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        db.add(
            User(
                email="admin_dash@example.com",
                mobile="9999988888",
                full_name="Root Admin",
                password_hash=hash_password("SuperAdmin123!"),
                role=UserRole.SUPER_ADMIN,
                is_active=True,
            )
        )
        db.commit()

    admin_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin_dash@example.com", "password": "SuperAdmin123!"},
    ).json()["access_token"]

    overview = client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {admin_token}"})
    assert overview.status_code == 200
    ov = overview.json()
    assert ov["total_shops"] == 1
    assert ov["queued_jobs"] == 1
    assert ov["total_revenue"] == "10.00"
    assert ov["payment_mode"] == "DEMO"

    devs = client.get("/api/v1/admin/devices", headers={"Authorization": f"Bearer {admin_token}"})
    assert devs.status_code == 200
    assert len(devs.json()) == 1

    sub = client.patch(
        f"/api/v1/admin/shops/{shop['shop_id']}/subscription",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"plan_name": "PRO_MONTHLY", "status": "ACTIVE"},
    )
    assert sub.status_code == 200
    assert sub.json()["subscription_status"] == "ACTIVE"

    logs = client.get("/api/v1/admin/audit-logs", headers={"Authorization": f"Bearer {admin_token}"})
    assert logs.status_code == 200
    assert len(logs.json()) >= 3

    # Non-admin cannot delete shop
    assert (
        client.delete(
            f"/api/v1/admin/shops/{shop['shop_id']}",
            headers={"Authorization": f"Bearer {owner_token}"},
        ).status_code
        == 403
    )

    # Deleting a shop with active QUEUED/PROCESSING paid jobs is blocked without force=true
    blocked_delete = client.delete(
        f"/api/v1/admin/shops/{shop['shop_id']}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert blocked_delete.status_code == 409

    # Forced delete marks active paid job payments as REFUND_PENDING and logs in audit log
    deleted = client.delete(
        f"/api/v1/admin/shops/{shop['shop_id']}",
        params={"force": "true"},
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert deleted.status_code == 200
    assert deleted.json()["refund_pending_count"] == 1
    assert client.get("/api/v1/admin/shops", headers={"Authorization": f"Bearer {admin_token}"}).json() == []

    from sqlalchemy import select
    from app.models.audit import AuditLog
    from app.models.enums import PaymentStatus
    from app.models.payment import Payment

    with SessionLocal() as db:
        refund_payments = db.scalars(
            select(Payment).where(Payment.payment_status == PaymentStatus.REFUND_PENDING)
        ).all()
        assert len(refund_payments) == 1
        assert refund_payments[0].amount == 10

        delete_log = db.scalar(
            select(AuditLog).where(AuditLog.action == "ADMIN_SHOP_DELETE")
        )
        assert delete_log is not None
        assert delete_log.metadata_json["forced"] is True
        assert delete_log.metadata_json["refund_pending_count"] == 1
        assert str(refund_payments[0].payment_id) in delete_log.metadata_json["refund_pending_payment_ids"]

    # Shop without active QUEUED/PROCESSING paid jobs can be deleted without force=true
    clean_shop = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Clean Delete Shop",
            "owner_name": "Ramesh",
            "mobile": "9876502222",
            "email": "cleandelete@example.com",
            "address": "Clean Road",
            "password": "ShopPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    clean_deleted = client.delete(
        f"/api/v1/admin/shops/{clean_shop['shop_id']}",
        headers={"Authorization": f"Bearer {admin_token}"},
    )
    assert clean_deleted.status_code == 200
    assert clean_deleted.json()["refund_pending_count"] == 0
