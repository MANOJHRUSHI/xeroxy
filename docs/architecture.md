# System Architecture

## High-Level Data Flow

1. **Shop Onboarding**: A shop owner registers via `POST /api/v1/auth/register-shop`. The backend creates a `SHOP_OWNER` user, a `Shop` record with a unique `shop_code` (`SHOP1001`, ...), default `ShopPricing`, a `TRIAL` `Subscription`, and a `QRCode` PNG pointing to `{FRONTEND_BASE_URL}/shop/{shop_code}`.
2. **Customer QR Flow**: Scanning the QR opens the shop's customer interface. The customer uploads a PDF to `POST /api/v1/customer/shops/{shop_code}/upload-pdf`.
3. **PDF Validation & Storage**: The backend checks `.pdf` extension, non-empty payload, configurable size limit (`MAX_PDF_SIZE_MB`), `%PDF-` magic bytes, non-encrypted status, and exact page count via PyMuPDF (`fitz`). Files are stored outside web roots with UUID filenames and retention timestamps.
4. **Authoritative Pricing & Demo Payment**: `POST /api/v1/customer/shops/{shop_code}/calculate-price` validates page ranges (`ALL` or `1-3, 5`) against `total_pdf_pages`, verifies shop capabilities (`supports_color`, `supports_duplex`, `supports_a3`), and computes the final price strictly from database `ShopPricing` rows. Customers create a pending order (`POST /api/v1/customer/shops/{shop_code}/orders`) and complete payment via the modular `DemoPaymentService` (`POST /api/v1/payments/demo/pay` or `/demo/cancel`). Payments are simulated (`payment_mode = DEMO`, no real money or gateway credentials collected), and a `PrintJob` is created and moved to `QUEUED` **only** after backend confirmation succeeds.
5. **Security Boundaries**:
   - Customer documents are never exposed publicly.
   - Shop owners and staff are strictly isolated to their own `shop_id`.
   - Print Agents (Phases 6–7) connect outbound over HTTPS only; the shop PC and printer are never exposed inbound.
