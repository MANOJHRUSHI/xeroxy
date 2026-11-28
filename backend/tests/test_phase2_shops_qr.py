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
