import fitz


def _make_sample_pdf(num_pages: int) -> bytes:
    doc = fitz.open()
    for i in range(num_pages):
        page = doc.new_page()
        page.insert_text((72, 72), f"Sample Xerox Test Page {i + 1}")
    data = doc.tobytes()
    doc.close()
    return data


def _create_shop(client, *, supports_a3: bool = False):
    resp = client.post(
        "/api/v1/auth/register-shop",
        json={
            "shop_name": "QuickPrint Hub",
            "owner_name": "Vikram",
            "mobile": "9777766666",
            "email": "quickprint@example.com",
            "address": "Main Market",
            "password": "ShopPassword123!",
            "supports_a3": supports_a3,
            "supports_color": True,
            "supports_duplex": True,
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_pdf_upload_validation_and_page_count(client):
    shop = _create_shop(client)
    shop_code = shop["shop_code"]

    # Reject non-PDF file
    bad_ext = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("notes.txt", b"hello world", "text/plain")},
    )
    assert bad_ext.status_code == 400

    # Reject fake .pdf header
    bad_magic = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("fake.pdf", b"NOT_A_REAL_PDF", "application/pdf")},
    )
    assert bad_magic.status_code == 400

    # Accept valid 5-page PDF
    pdf_bytes = _make_sample_pdf(5)
    ok = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("assignment.pdf", pdf_bytes, "application/pdf")},
    )
    assert ok.status_code == 201, ok.text
    data = ok.json()
    assert data["total_pdf_pages"] == 5
    assert data["original_filename"] == "assignment.pdf"
    assert len(data["sha256_hash"]) == 64


def test_page_range_validation_and_price_calculation(client):
    shop = _create_shop(client, supports_a3=False)
    shop_code = shop["shop_code"]
    owner_token = shop["access_token"]

    # Configure deterministic pricing
    pricing_update = client.put(
        "/api/v1/owner/pricing",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "bw_per_page": "2.00",
            "color_per_page": "10.00",
            "single_sided_fee": "0.00",
            "double_sided_fee": "1.00",
            "a4_surcharge_per_page": "0.00",
            "a3_surcharge_per_page": "5.00",
            "copy_handling_fee": "0.50",
            "minimum_order_amount": "5.00",
        },
    )
    assert pricing_update.status_code == 200

    upload = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("thesis.pdf", _make_sample_pdf(6), "application/pdf")},
    ).json()

    # Invalid page range (> total_pages)
    bad_range = client.post(
        f"/api/v1/customer/shops/{shop_code}/calculate-price",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "1-7",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A4",
            "copies": 1,
        },
    )
    assert bad_range.status_code == 400

    # Unsupported A3 rejected
    bad_a3 = client.post(
        f"/api/v1/customer/shops/{shop_code}/calculate-price",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "ALL",
            "color_mode": "BW",
            "duplex_mode": "SINGLE",
            "paper_size": "A3",
            "copies": 1,
        },
    )
    assert bad_a3.status_code == 400

    # Valid custom range: "1-2, 5" -> 3 pages, COLOR (10.00), DOUBLE (+1.00), 2 copies (+0.50*2 = +1.00)
    # 3 * 2 * 10.00 + 1.00 + 1.00 = 62.00
    quote = client.post(
        f"/api/v1/customer/shops/{shop_code}/calculate-price",
        json={
            "upload_id": upload["upload_id"],
            "upload_token": upload["upload_token"],
            "page_range_spec": "1-2, 5",
            "color_mode": "COLOR",
            "duplex_mode": "DOUBLE",
            "paper_size": "A4",
            "copies": 2,
        },
    )
    assert quote.status_code == 200, quote.text
    q = quote.json()
    assert q["selected_page_count"] == 3
    assert q["pages_subtotal"] == "60.00"
    assert q["duplex_or_sided_fee"] == "1.00"
    assert q["copy_handling_fee"] == "1.00"
    assert q["final_amount"] == "62.00"
