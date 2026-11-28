from app.core.security import hash_password
from app.db.session import get_session_factory
from app.models.enums import UserRole
from app.models.user import User


def _register_shop(client, *, email: str, shop_name: str, supports_a3: bool = False):
    resp = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": shop_name,
            "owner_name": "Owner Name",
            "mobile": "9876543210",
            "email": email,
            "address": "123 College Road, Bengaluru",
            "password": "StrongPassword123!",
            "supports_a3": supports_a3,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_customer_register_and_login(client):
    reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "full_name": "Ananya Rao",
            "email": "ananya@example.com",
            "mobile": "9123456789",
            "password": "CustomerPass123!",
        },
    )
    assert reg.status_code == 201
    data = reg.json()
    assert data["user"]["role"] == "CUSTOMER"

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "ananya@example.com", "password": "CustomerPass123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    # Customer cannot access shop owner or super admin routes
    assert client.get("/api/v1/owner/shop", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert client.get("/api/v1/admin/shops", headers={"Authorization": f"Bearer {token}"}).status_code == 403


def test_shop_isolation_and_staff_permissions(client):
    shop1 = _register_shop(client, email="owner1@example.com", shop_name="Alpha Xerox")
    shop2 = _register_shop(client, email="owner2@example.com", shop_name="Beta Print")

    token1 = shop1["access_token"]
    token2 = shop2["access_token"]

    # Owner 1 sees only Shop 1
    me1 = client.get("/api/v1/owner/shop", headers={"Authorization": f"Bearer {token1}"})
    assert me1.status_code == 200
    assert me1.json()["shop_code"] == shop1["shop_code"]

    # Owner 2 sees only Shop 2
    me2 = client.get("/api/v1/owner/shop", headers={"Authorization": f"Bearer {token2}"})
    assert me2.status_code == 200
    assert me2.json()["shop_code"] == shop2["shop_code"]

    # Owner 1 creates staff for Shop 1
    staff_resp = client.post(
        "/api/v1/owner/staff",
        headers={"Authorization": f"Bearer {token1}"},
        json={
            "full_name": "Counter Staff",
            "email": "staff1@example.com",
            "mobile": "9000011111",
            "password": "StaffPassword123!",
        },
    )
    assert staff_resp.status_code == 201
    staff_id = staff_resp.json()["staff_id"]

    # Owner 2 cannot toggle Owner 1's staff
    cross_toggle = client.patch(
        f"/api/v1/owner/staff/{staff_id}/toggle",
        headers={"Authorization": f"Bearer {token2}"},
    )
    assert cross_toggle.status_code == 404

    # Staff logs in and can view Shop 1, but cannot update pricing or add staff or hit admin
    staff_login = client.post(
        "/api/v1/auth/login",
        json={"email": "staff1@example.com", "password": "StaffPassword123!"},
    )
    assert staff_login.status_code == 200
    staff_token = staff_login.json()["access_token"]
    assert (
        client.get("/api/v1/owner/shop", headers={"Authorization": f"Bearer {staff_token}"}).json()["shop_code"]
        == shop1["shop_code"]
    )
    assert (
        client.put(
            "/api/v1/owner/pricing",
            headers={"Authorization": f"Bearer {staff_token}"},
            json={"bw_per_page": "5.00", "color_per_page": "15.00"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/admin/shops", headers={"Authorization": f"Bearer {staff_token}"}).status_code == 403


def test_super_admin_access_control(client):
    _register_shop(client, email="shopadmincheck@example.com", shop_name="Campus Print")

    SessionLocal = get_session_factory()
    with SessionLocal() as db:
        admin = User(
            email="superadmin@smartprint.local",
            mobile="9999999999",
            full_name="Platform Admin",
            password_hash=hash_password("SuperAdmin123!"),
            role=UserRole.SUPER_ADMIN,
            is_active=True,
        )
        db.add(admin)
        db.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"email": "superadmin@smartprint.local", "password": "SuperAdmin123!"},
    )
    assert login.status_code == 200
    admin_token = login.json()["access_token"]

    shops_resp = client.get("/api/v1/admin/shops", headers={"Authorization": f"Bearer {admin_token}"})
    assert shops_resp.status_code == 200
    shops = shops_resp.json()
    assert len(shops) == 1
    shop_id = shops[0]["id"]

    deactivate = client.patch(
        f"/api/v1/admin/shops/{shop_id}/status",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={"is_active": False},
    )
    assert deactivate.status_code == 200
    assert deactivate.json()["is_active"] is False
