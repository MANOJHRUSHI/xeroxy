def test_shop_registration_and_qr_generation(client):
    reg = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Sri Sai Xerox",
            "owner_name": "Karthik",
            "mobile": "9888877777",
            "email": "srisai@example.com",
            "address": "Opposite Engineering Gate",
            "password": "OwnerPassword123!",
            "supports_a3": True,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert reg.status_code == 201
    payload = reg.json()
    shop_code = payload["shop_code"]
    assert shop_code == "SHOP1001"
    assert payload["qr_target_url"] == "https://print.example.com/shop/SHOP1001"

    pub = client.get(f"/api/v1/shops/public/{shop_code}")
    assert pub.status_code == 200
    assert pub.json()["name"] == "Sri Sai Xerox"
    assert pub.json()["supports_a3"] is True

    qr_resp = client.get(f"/api/v1/shops/{shop_code}/qr")
    assert qr_resp.status_code == 200
    assert qr_resp.headers["content-type"] == "image/png"
    assert qr_resp.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_qr_regenerates_when_frontend_base_url_changes(client, monkeypatch):
    reg = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "LAN QR Xerox",
            "owner_name": "Manoj",
            "mobile": "9888877777",
            "email": "lanqr@example.com",
            "address": "Main Gate",
            "password": "OwnerPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    shop_code = reg["shop_code"]
    owner_token = reg["access_token"]

    first_qr = client.get(f"/api/v1/shops/{shop_code}/qr").content

    from app.core.config import get_settings

    monkeypatch.setenv("FRONTEND_BASE_URL", "http://192.168.1.99:5173")
    get_settings.cache_clear()

    second_qr = client.get(f"/api/v1/shops/{shop_code}/qr").content
    assert second_qr != first_qr

    owner_shop = client.get(
        "/api/v1/owner/shop", headers={"Authorization": f"Bearer {owner_token}"}
    ).json()
    assert owner_shop["qr_target_url"] == f"http://192.168.1.99:5173/shop/{shop_code}"


def test_shop_code_race_retries_on_integrity_error(client, monkeypatch):
    # Create first shop -> SHOP1001
    first = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "First Shop",
            "owner_name": "Owner One",
            "mobile": "9888811111",
            "email": "first_race@example.com",
            "address": "Gate 1",
            "password": "OwnerPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert first.status_code == 201
    assert first.json()["shop_code"] == "SHOP1001"

    from app.services import auth_service

    real_gen = auth_service._generate_next_shop_code
    calls = {"count": 0}

    def flaky_gen(db):
        calls["count"] += 1
        if calls["count"] == 1:
            return "SHOP1001"  # Simulate race colliding with existing SHOP1001
        return real_gen(db)

    monkeypatch.setattr(auth_service, "_generate_next_shop_code", flaky_gen)

    second = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Second Shop",
            "owner_name": "Owner Two",
            "mobile": "9888822222",
            "email": "second_race@example.com",
            "address": "Gate 2",
            "password": "OwnerPassword123!",
            "supports_a3": True,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["shop_code"] == "SHOP1002"
    assert calls["count"] >= 2

    # Exhausting all retries returns clean 503 error instead of 500
    from sqlalchemy.exc import IntegrityError
    from sqlalchemy.orm import Session

    real_flush = Session.flush

    def always_collide_shop_flush(self, objects=None):
        if any(isinstance(obj, auth_service.Shop) for obj in self.new):
            raise IntegrityError("INSERT INTO shops ...", {}, Exception("duplicate shop_code"))
        return real_flush(self, objects)

    monkeypatch.setattr(Session, "flush", always_collide_shop_flush)
    exhausted = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "Fail Shop",
            "owner_name": "Owner Three",
            "mobile": "9888833333",
            "email": "third_race@example.com",
            "address": "Gate 3",
            "password": "OwnerPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert exhausted.status_code == 503
