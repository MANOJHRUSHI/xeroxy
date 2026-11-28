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


def test_pricing_partial_update_preserves_unset_fields_and_validates(client):
    shop = _create_shop(client, supports_a3=True)
    owner_token = shop["access_token"]

    initial = client.put(
        "/api/v1/owner/pricing",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={
            "bw_per_page": "3.00",
            "color_per_page": "12.00",
            "a3_surcharge_per_page": "15.00",
            "minimum_order_amount": "10.00",
        },
    )
    assert initial.status_code == 200, initial.text
    assert initial.json()["a3_surcharge_per_page"] == "15.00"

    # Update only bw_per_page; a3_surcharge_per_page and other fields stay intact
    partial = client.put(
        "/api/v1/owner/pricing",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"bw_per_page": "4.50"},
    )
    assert partial.status_code == 200, partial.text
    body = partial.json()
    assert body["bw_per_page"] == "4.50"
    assert body["color_per_page"] == "12.00"
    assert body["a3_surcharge_per_page"] == "15.00"
    assert body["minimum_order_amount"] == "10.00"

    # Validation still rejects invalid values and explicit nulls
    bad_min = client.put(
        "/api/v1/owner/pricing",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"bw_per_page": "0.01"},
    )
    assert bad_min.status_code == 422

    bad_null = client.put(
        "/api/v1/owner/pricing",
        headers={"Authorization": f"Bearer {owner_token}"},
        json={"bw_per_page": None},
    )
    assert bad_null.status_code == 422


def test_upload_token_lifetime_matches_file_retention(client, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from app.core.config import get_settings
    from app.core.security import decode_token

    settings = get_settings()
    assert settings.upload_token_expire_minutes >= settings.FILE_RETENTION_HOURS * 60

    shop = _create_shop(client)
    resp = client.post(
        f"/api/v1/customer/shops/{shop['shop_code']}/upload-pdf",
        files={"file": ("life.pdf", _make_sample_pdf(1), "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    decoded = decode_token(data["upload_token"], expected_type="upload")
    token_exp = datetime.fromtimestamp(decoded["exp"], tz=timezone.utc)
    file_exp = datetime.fromisoformat(data["expires_at"])
    if file_exp.tzinfo is None:
        file_exp = file_exp.replace(tzinfo=timezone.utc)
    # Token expiry must cover at least the file retention lifetime (allow small clock tolerance)
    assert token_exp >= file_exp - timedelta(seconds=5)

    # Raising FILE_RETENTION_HOURS raises effective upload token lifetime too
    monkeypatch.setenv("FILE_RETENTION_HOURS", "48")
    get_settings.cache_clear()
    updated_settings = get_settings()
    assert updated_settings.upload_token_expire_minutes == 48 * 60
    get_settings.cache_clear()


def test_upload_rejects_oversized_content_length_and_streams_in_chunks(client, monkeypatch):
    import asyncio
    from fastapi import HTTPException
    from app.api.v1 import customer as customer_api
    from app.core.config import get_settings
    from app.services.pdf_service import validate_and_store_pdf

    shop = _create_shop(client)
    shop_code = shop["shop_code"]

    monkeypatch.setenv("MAX_PDF_SIZE_MB", "1")
    get_settings.cache_clear()

    # 1. Oversized payload rejected before validate_and_store_pdf is called
    called = {"store": False}

    async def spy_store(upload):
        called["store"] = True
        return await validate_and_store_pdf(upload)

    monkeypatch.setattr(customer_api, "validate_and_store_pdf", spy_store)

    big_payload = b"%PDF-1.4\n" + (b"0" * (1024 * 1024 + 128 * 1024))
    oversized = client.post(
        f"/api/v1/customer/shops/{shop_code}/upload-pdf",
        files={"file": ("huge.pdf", big_payload, "application/pdf")},
    )
    assert oversized.status_code == 413
    assert called["store"] is False

    # 2. Streaming chunk reader aborts immediately once max size is exceeded without reading remaining chunks
    class ChunkedFakeUpload:
        def __init__(self, chunks):
            self.filename = "stream.pdf"
            self.size = None
            self._chunks = iter(chunks)
            self.reads = 0

        async def read(self, n=-1):
            assert n > 0, "validate_and_store_pdf must read in bounded chunks"
            self.reads += 1
            return next(self._chunks, b"")

    chunk_512k = b"A" * (512 * 1024)
    fake_upload = ChunkedFakeUpload(
        [b"%PDF-1.4\n" + chunk_512k, chunk_512k, chunk_512k, chunk_512k]
    )
    try:
        try:
            asyncio.run(validate_and_store_pdf(fake_upload))
            assert False, "Expected 413 HTTPException"
        except HTTPException as exc:
            assert exc.status_code == 413
            # Aborted on the 2nd chunk once 1 MB was exceeded (never read chunks 3 or 4)
            assert fake_upload.reads == 2
    finally:
        get_settings.cache_clear()
