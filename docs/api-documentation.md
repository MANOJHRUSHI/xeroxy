# API Documentation (Complete)

Interactive OpenAPI/Swagger documentation is served at `/docs` and ReDoc at `/redoc`.

> **Payment Mode:** Endpoints under `/api/v1/payments/demo/*` simulate payments (`payment_mode = DEMO`) without collecting real funds or sensitive credentials.

## Endpoints (`/api/v1`)

### Authentication (`/auth`)
- `POST /auth/register-customer` — Register a `CUSTOMER` account.
- `POST /auth/register-shop` — Register a `SHOP_OWNER`, create a unique `SHOP1001+` shop, initialize default pricing & trial subscription, and generate QR PNG.
- `POST /auth/login` — Authenticate and receive access + refresh JWTs.
- `POST /auth/refresh` — Exchange a refresh token for new tokens.
- `POST /auth/change-password` — Update authenticated user's password.
- `GET /auth/me` — Fetch current user profile and shop metadata.

### Public Shop & QR (`/shops`)
- `GET /shops/public/{shop_code}` — Fetch shop name, address, active status, printer capabilities, and pricing.
- `GET /shops/{shop_code}/qr` — Download the shop's QR code PNG.

### Customer (`/customer`)
- `POST /customer/shops/{shop_code}/upload-pdf` — Validate PDF, detect page count, store privately, and return `upload_id` + `upload_token`.
- `POST /customer/shops/{shop_code}/calculate-price` — Validate options/page range and return authoritative price breakdown.
- `POST /customer/shops/{shop_code}/orders` — Create `Order` (`PENDING_PAYMENT`) and `DEMO` `Payment` (`PENDING`).
- `GET /customer/orders/{order_code}` — View order, demo payment, and print-job status (`order_access_token` or authenticated customer).
- `GET /customer/my-orders` (`CUSTOMER`) — List authenticated customer's orders.

### Demo Payments (`/payments`)
- `POST /payments/demo/pay` — Validate order & amount, simulate `SUCCESS`/`FAILED`, generate `DEMO-TXN-*`, and create + queue `PrintJob` only on `SUCCESS`.
- `POST /payments/demo/cancel` — Cancel pending order & demo payment without creating a `PrintJob`.

### Print Agent (`/agent`)
- `POST /agent/devices/register` (`SHOP_OWNER`) — Register a Windows PC and issue one-time `device_token`.
- `POST /agent/heartbeat` (`Device`) — Report online status, selected printer, and available printers.
- `POST /agent/jobs/claim` (`Device`) — Atomically claim & lock one `QUEUED` job (`204` when empty).
- `GET /agent/jobs/{job_id}/items/{item_id}/download` (`Device` + `download_token`) — Authenticated PDF download restricted to claiming device.
- `POST /agent/jobs/{job_id}/renew-lock` (`Device`) — Extend the active `PROCESSING` job lock by 5 minutes (`LOCK_DURATION_MINUTES`); returns `403` if another device holds the lock and `409` if expired or not `PROCESSING`.
- `POST /agent/jobs/{job_id}/status` (`Device`) — Report `PROCESSING`, `SUBMITTED_TO_SPOOLER`, `COMPLETED`, `FAILED` (with retry support), or `NEEDS_MANUAL_CHECK`.
- `POST /agent/jobs/{job_id}/complete` (`Device`) — Mark a `SUBMITTED_TO_SPOOLER` (or `PROCESSING`) job as `COMPLETED` after spooler output finishes.

### Shop Owner & Staff (`/owner`)
- `GET /owner/dashboard` (`SHOP_OWNER`, `STAFF`) — Real-time order, job, revenue, and device metrics.
- `GET /owner/orders` (`SHOP_OWNER`, `STAFF`) — List shop orders with PDF, payment, and job details.
- `GET /owner/jobs`, `GET /owner/jobs/{job_id}` (`SHOP_OWNER`, `STAFF`) — View queued/active/completed print jobs and status logs.
- `PATCH /owner/jobs/{job_id}/status`, `POST /owner/jobs/{job_id}/complete` (`SHOP_OWNER`, `STAFF`) — Permitted manual status updates and spooler completion confirmation.
- `GET /owner/devices` (`SHOP_OWNER`, `STAFF`), `PATCH /owner/devices/{device_id}/toggle` (`SHOP_OWNER`).
- `GET/PUT /owner/shop`, `GET/PUT /owner/pricing`, `GET/POST /owner/staff`, `PATCH /owner/staff/{staff_id}/toggle` (`SHOP_OWNER`).

### Super Admin (`/admin`)
- `GET /admin/overview` (`SUPER_ADMIN`) — System-wide counts, revenue, DB & payment mode health.
- `GET /admin/shops`, `PATCH /admin/shops/{shop_id}/status`, `PATCH /admin/shops/{shop_id}/subscription`, `DELETE /admin/shops/{shop_id}` (`SUPER_ADMIN`).
- `GET /admin/devices`, `GET /admin/errors`, `GET /admin/audit-logs`, `POST /admin/retention/cleanup` (`SUPER_ADMIN`).
