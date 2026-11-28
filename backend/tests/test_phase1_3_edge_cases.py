import fitz


def _make_sample_pdf(num_pages: int) -> bytes:
    doc = fitz.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Edge Test Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def test_refresh_token_and_change_password(client):
    reg = client.post(
        "/api/v1/auth/register-customer",
        json={
            "full_name": "Rahul Verma",
            "email": "rahul@example.com",
            "mobile": "9111122222",
            "password": "OldPassword123!",
        },
    ).json()

    refreshed = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": reg["refresh_token"]},
    )
    assert refreshed.status_code == 200
    access = refreshed.json()["access_token"]

    changed = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {access}"},
        json={
            "current_password": "OldPassword123!",
            "new_password": "NewPassword456!",
        },
    )
    assert changed.status_code == 200

    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "rahul@example.com", "password": "OldPassword123!"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "rahul@example.com", "password": "NewPassword456!"},
        ).status_code
        == 200
    )


def test_minimum_order_and_inverted_range_and_empty_pdf(client):
    shop = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "MinOrder Print",
            "owner_name": "Meera",
            "mobile": "9444455555",
            "email": "minorder@example.com",
            "address": "Campus Lane",
            "password": "OwnerPassword123!",
            "supports_a3": False,
            "supports_color": True,
            "supports_duplex": True,
        },
    ).json()
    shop_code = shop["shop_code"]

    # Reject empty PDF upload
    empty_resp = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty_resp.status_code == 400

    upload = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("onepage.pdf", _make_sample_pdf(3), "application/pdf")},
    ).json()

    # Reject inverted range 3-1
    inv = client.post(
        f"/api/v1/customer/shops/{shop_code}/calculate-price",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "3-1",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    )
    assert inv.status_code == 400

    # 1 page * 2.00 = 2.00 -> bumped to default minimum_order_amount 5.00
    quote = client.post(
        f"/api/v1/customer/shops/{shop_code}/calculate-price",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "2",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    )
    assert quote.status_code == 200
    q = quote.json()
    assert q["pages_subtotal"] == "2.00"
    assert q["minimum_adjustment"] == "3.00"
    assert q["final_amount"] == "5.00"
