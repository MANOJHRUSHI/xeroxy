# Database Design

The PostgreSQL schema uses UUID primary keys, strict foreign key constraints, unique constraints, indexes on query columns, and UTC `created_at` / `updated_at` timestamps.

## Tables

- `users`: Accounts across `CUSTOMER`, `SHOP_OWNER`, `STAFF`, and `SUPER_ADMIN` roles.
- `shops`: Registered shops with unique `shop_code` (`SHOP1001+`), owner foreign key, and printer capability flags (`supports_a3`, `supports_color`, `supports_duplex`).
- `shop_staff`: Links `STAFF` users to a single `shop_id`.
- `shop_pricing`: Per-shop pricing rules (`bw_per_page`, `color_per_page`, `single_sided_fee`, `double_sided_fee`, `a4_surcharge_per_page`, `a3_surcharge_per_page`, `copy_handling_fee`, `minimum_order_amount`, `currency`).
- `qr_codes`: Generated QR code target URL and image path per shop.
- `subscriptions`: Shop SaaS plan and status (`TRIAL`, `ACTIVE`, `PAST_DUE`, `SUSPENDED`).
- `devices`: Registered shop Print Agent installations with hashed device tokens, selected printer, capabilities JSON, status, and last heartbeat timestamp.
- `orders`: Customer print orders (`PENDING_PAYMENT`, `PAID`, `CANCELLED`, `FAILED`) linked to a `PrintJob` only after payment succeeds.
- `print_jobs`: Print job queue headers (`QUEUED` → `PROCESSING` → `SUBMITTED_TO_SPOOLER` / `COMPLETED` / `FAILED` / `NEEDS_MANUAL_CHECK` / `CANCELLED`), atomic lock timestamps, and retry counters.
- `print_job_items`: Uploaded PDF metadata (`stored_filename`, `sha256_hash`, `total_pdf_pages`), selected print options, calculated price, and retention expiry timestamps.
- `print_job_logs`: Append-only audit trail of every job status transition.
- `payments` & `payment_events`: Payment transaction records (`payment_id`, `order_id`, unique `transaction_id`, `payment_method`, `payment_status`, `amount`, `currency`, `payment_mode = DEMO`) and payment event logs. Currently populated by `DemoPaymentService` (simulated payments, no real funds).
- `audit_logs`: Security and administrative action logs.
