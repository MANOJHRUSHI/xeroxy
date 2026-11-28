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


def test_expired_or_invalid_token_on_optional_vs_protected_routes(client):
    from datetime import datetime, timedelta, timezone
    import jwt
    from app.core.config import get_settings

    shop = _register_shop(client, email="opt_owner@example.com", shop_name="Optional Auth Shop")
    shop_code = shop["shop_code"]

    settings = get_settings()
    expired_token = jwt.encode(
        {
            "sub": shop["user"]["id"],
            "role": "SHOP_OWNER",
            "shop_id": shop["shop_id"],
            "type": "access",
            "exp": datetime.now(timezone.utc) - timedelta(minutes=10),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    minimal_pdf = (
        b"%PDF-1.4\n1 0 obj<<>>endobj\n"
        b"2 0 obj<< /Type /Catalog /Pages 3 0 R >>endobj\n"
        b"3 0 obj<< /Type /Pages /Kids [4 0 R] /Count 1 >>endobj\n"
        b"4 0 obj<< /Type /Page /Parent 3 0 R /MediaBox [0 0 200 200] >>endobj\n"
        b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n0000000028 00000 n \n"
        b"0000000075 00000 n \n0000000130 00000 n \ntrailer<< /Size 5 /Root 2 0 R >>\n"
        b"startxref\n200\n%%EOF"
    )

    for bad_token in (expired_token, "not-a-valid-jwt"):
        # Public route using get_optional_user must treat bad/expired token as guest
        pub_resp = client.post(
            f"/api/v1/customer/shops/{shop_code}/upload-pdf",
            headers={"Authorization": f"Bearer {bad_token}"},
            files={"file": ("doc.pdf", minimal_pdf, "application/pdf")},
        )
        assert pub_resp.status_code == 201, pub_resp.text

        # Protected route must still return 401
        prot_resp = client.get(
            "/api/v1/owner/shop",
            headers={"Authorization": f"Bearer {bad_token}"},
        )
        assert prot_resp.status_code == 401


def test_password_72_utf8_byte_limit_preserves_existing_logins(client):
    # Multi-byte UTF-8 password (25 emojis = 25 chars < 72 chars, but 100 UTF-8 bytes > 72 bytes)
    emoji_too_long = "🔑" * 25
    too_long_reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "full_name": "Byte Limit User",
            "email": "bytes@example.com",
            "mobile": "9123400000",
            "password": emoji_too_long,
        },
    )
    assert too_long_reg.status_code == 422

    # Valid 72-byte password succeeds and existing users still log in normally
    valid_72 = "a" * 72
    ok_reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "full_name": "Exact 72 User",
            "email": "exact72@example.com",
            "mobile": "9123400001",
            "password": valid_72,
        },
    )
    assert ok_reg.status_code == 201

    ok_login = client.post(
        "/api/v1/auth/login",
        json={"email": "exact72@example.com", "password": valid_72},
    )
    assert ok_login.status_code == 200

    # Oversized password on login fails cleanly with 401 instead of raising ValueError 500
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "exact72@example.com", "password": "a" * 80},
    )
    assert bad_login.status_code == 401


def test_password_change_invalidates_tokens_and_logout_revokes_refresh(client):
    reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "full_name": "Token Version User",
            "email": "tokver@example.com",
            "mobile": "9123400011",
            "password": "InitialPassword1!",
        },
    )
    assert reg.status_code == 201
    old_access = reg.json()["access_token"]
    old_refresh = reg.json()["refresh_token"]

    # Pre-change tokens work
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 200
    ref_ok = client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh})
    assert ref_ok.status_code == 200

    # Password change bumps token_version -> old access and refresh tokens stop working
    chg = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {old_access}"},
        json={"current_password": "InitialPassword1!", "new_password": "UpdatedPassword2!"},
    )
    assert chg.status_code == 200
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {old_access}"}).status_code == 401
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": old_refresh}).status_code == 401

    # Re-login issues fresh tokens with new version
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "tokver@example.com", "password": "UpdatedPassword2!"},
    )
    assert login.status_code == 200
    new_access = login.json()["access_token"]
    new_refresh = login.json()["refresh_token"]
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 200

    # Logout revokes refresh token (and current access token)
    out = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {new_access}"},
        json={"refresh_token": new_refresh},
    )
    assert out.status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh}).status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {new_access}"}).status_code == 401
