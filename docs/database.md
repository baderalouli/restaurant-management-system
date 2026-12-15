# Database — Restaurant Management System

Development: **SQLite**. Production target: **PostgreSQL 16**.
ORM: SQLAlchemy. Models must stay portable between the two (no SQLite-only types or
functions in application code) so the production migration is a configuration +
data-migration exercise, not a rewrite.

## Milestone 1 tables

### `users`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `username` | string, unique | Login identifier |
| `password_hash` | string | Argon2id hash only — never plain text |
| `full_name` | string | |
| `is_active` | boolean | Inactive users cannot log in |
| `created_at` / `updated_at` | timestamp (UTC) | |
| `deleted_at` | timestamp, nullable | Soft delete |

Roles/permissions are normalised: `roles` (the 8 RBAC roles), `permissions`
(e.g. `orders.create`, `kitchen.update`, `payments.create`, `audit.view`) and their
join tables to users/roles. Endpoints check permissions; roles bundle permissions.
`revoked_tokens` stores logged-out JWT identifiers so logout is effective server-side.

### `categories` / `products`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `name` | string | French display name |
| `category_id` | FK → `categories.id` | Nullable if uncategorised |
| `price` | `Decimal` / `NUMERIC(12,2)` | MAD, tax treatment per rounding policy below |
| `is_active` | boolean | Inactive products hidden from POS |
| `created_at` / `updated_at` / `deleted_at` | timestamp | Soft delete via `deleted_at` |

### `orders`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `status` | enum/string | State machine: `DRAFT`, `CONFIRMED`, `SENT_TO_KITCHEN`, `PREPARING`, `READY`, `SERVED`, `COMPLETED`, `CANCELLED` |
| `created_by` | FK → `users.id` | Waiter/cashier who opened the order |
| `subtotal` / `tax_amount` / `discount_amount` / `total` | `Decimal` / `NUMERIC(12,2)` | Always computed server-side from items |
| `cancel_reason` | string, nullable | Required when `status = CANCELLED` |
| `created_at` / `updated_at` | timestamp (UTC) | |
| `deleted_at` | timestamp, nullable | Soft delete (orders are normally cancelled, not deleted) |

Future columns (later milestones): `table_id`, `customer_id`, `order_type`
(dine-in/takeaway/delivery), `delivery_id`, `cash_session_id`.

### `order_items`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `order_id` | FK → `orders.id` | |
| `product_id` | FK → `products.id` | |
| `product_name` | string | Snapshot at order time (menu renames must not rewrite history) |
| `unit_price` | `Decimal` / `NUMERIC(12,2)` | Snapshot at order time |
| `quantity` | integer (or `Decimal` for weighed items, later) | Positive |
| `line_total` | `Decimal` / `NUMERIC(12,2)` | `unit_price × quantity`, server-side |
| `notes` | string, nullable | e.g. "sans oignon" |

### `payments`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `order_id` | FK → `orders.id` | |
| `method` | enum/string | `CASH`, `CARD` (more later) |
| `amount` | `Decimal` / `NUMERIC(12,2)` | Amount tendered/recorded |
| `change_due` | `Decimal` / `NUMERIC(12,2)` | Computed server-side for cash |
| `received_by` | FK → `users.id` | Cashier |
| `created_at` | timestamp (UTC) | Payments are immutable once recorded |

### `audit_logs`

| Column | Type | Notes |
|---|---|---|
| `id` | PK | |
| `actor_id` | FK → `users.id`, nullable | Null only for system events |
| `action` | string | e.g. `LOGIN`, `ORDER_TRANSITION`, `PAYMENT_RECORDED`, `ORDER_CANCELLED` |
| `entity_type` / `entity_id` | string / id | What was acted on |
| `details` | JSON/text | From→to status, amounts, reason — no secrets/passwords |
| `created_at` | timestamp (UTC) | Append-only: no update/delete path in the app |

## Money: `Decimal` rules

- Python: `decimal.Decimal` for every price, tax, discount, total, payment and change.
  **Never `float`** for money anywhere in the backend.
- Database: `NUMERIC(12,2)` in PostgreSQL; SQLAlchemy `Numeric(12, 2)` (stored
  faithfully in SQLite as well).
- Rounding policy: round half-up (`ROUND_HALF_UP`) to 2 decimals at line-total and
  order-total level. Milestone 1 computation: per-line tax from the product's
  `tax_rate` (percent), then `discount_percent` applied to (subtotal + tax),
  `total = subtotal + tax − discount`. The policy must live in one place and be
  covered by tests — change it there, nowhere else.
- Totals are always recomputed server-side from `order_items`; client-sent totals are
  ignored/rejected.
- Currency: MAD. Display formatting (e.g. `45,00 DH`) is a frontend concern; storage
  and API values stay plain decimals.

## Soft delete

Business entities (`users`, `products`, `orders`, and future tables/customers/etc.)
carry `deleted_at`. Queries exclude soft-deleted rows by default; history
(`order_items` snapshots, `payments`, `audit_logs`) remains intact and reconcilable.
Hard deletes are reserved for development data cleanup.

## Seed separation

- Schema creation/migrations and seed data are separate concerns:
  `python -m app.seed` only inserts data (8 dev role accounts + sample
  categories/products); it does not define the schema.
- The seed is **idempotent** (safe to run twice: existing dev users/products are not
  duplicated) and **DEV ONLY** — it must never run automatically in production, and
  its credentials (see README) must be changed/removed before any real deployment.
  It creates all 8 roles + permissions, 5 dev users (`admin`, `manager`, `cashier`,
  `waiter`, `kitchen`), sample categories and Moroccan sample products in MAD.
- Production first-run (later milestone) creates the owner account through a setup
  flow, not through the dev seed.

## PostgreSQL path

1. `docker-compose.yml` already provides PostgreSQL 16 (env-driven credentials,
   named volume). The backend service joins it in the Docker/PostgreSQL milestone
   once a backend `Dockerfile` exists.
2. Switch by configuration only: set `DATABASE_URL=postgresql+psycopg://…` in `.env`
   (SQLite dev default: `sqlite:///./rms.db`).
3. Introduce Alembic migrations before the first production deployment; from then on,
   schema changes ship as migrations, never as manual edits.
4. Migrate existing SQLite data with a scripted copy + reconciliation checks
   (row counts, sum of `orders.total`, sum of `payments.amount`) before cut-over.
5. Watch the known portability traps: boolean handling, timezone-aware timestamps
   (store UTC), `Decimal`/`NUMERIC` precision, enum types, and concurrent writers
   (SQLite locking disappears under PostgreSQL — re-test order/payment concurrency).

## Conventions

- Timestamps: UTC in storage, `Africa/Casablanca` for display.
- Foreign keys enforced (`PRAGMA foreign_keys=ON` on SQLite connections).
- Indexes on `orders(status, created_at)`, `order_items(order_id)`,
  `payments(order_id)`, `audit_logs(created_at)`, `products(category_id)`.
- No secrets, passwords or tokens in any table except Argon2id password hashes.

## Milestone 2 tables (migration `0002_tables_reservations`)

`dining_areas`, `restaurant_tables` (status lifecycle, `waiter_id`, floor-plan
`pos_x/pos_y`, soft delete), `reservations` (table, party size, time range,
status, linked `order_id`); `orders` gains nullable `table_id` and `waiter_id`
FKs. Overlap protection for reservations is enforced in the service layer
(active statuses PENDING/CONFIRMED/SEATED) and covered by tests.

## Milestone 3 tables (2026-12-15)

`suppliers`, `ingredients` (unit, `current_stock`/`min_stock` NUMERIC(14,3),
`unit_cost` NUMERIC(12,4) MAD), `stock_movements` (signed `quantity_delta`,
`quantity_after`, type IN/OUT/ADJUSTMENT/WASTE/ORDER_DEDUCTION/PURCHASE,
reference to order/purchase), `recipe_items` (unique product+ingredient,
quantity per portion, waste %), `purchase_orders` + `purchase_order_items`
(ordered/received quantities, unit cost, Decimal totals). Migration:
`0003_inventory_recipes_suppliers`. Stock only changes through movements in
the same transaction; negative stock is rejected unless
`ALLOW_NEGATIVE_STOCK=true` or an audited `inventory.override` is used.

## Milestone 3.5 tables (2026-12-15)

`app_settings` (key/value), `table_qr_tokens` (table or TAKEAWAY kind,
`token_hash` unique, active flag, expiry, last used), `staff_notifications`.
`orders` gains `source` (POS/QR), `idempotency_key` (unique) and
`tracking_token_hash` (unique). Migration: `0004_qr_ordering`.

## Milestone 4 tables (2026-12-15, migration `0005_cash_customers_delivery_employees`)

`cash_sessions` (OPEN/CLOSED, opening float, counted/expected/variance Decimal),
`cash_movements` (append-only IN/OUT/EXPENSE/WITHDRAWAL with reason),
`customers` (unique phone, soft delete, cached `loyalty_points`),
`loyalty_transactions` (append-only ledger, optional order link),
`delivery_zones` (fee/min order/ETA), `deliveries` (unique order, fee snapshot,
status lifecycle, driver, timestamps), `employees` (optional unique user link,
position, base salary), `shifts` (overlap-checked), `attendance`
(clock-in/out). `orders` gains `customer_id` + `delivery_fee` (included in
server-side total recalculation); `payments` gains `cash_session_id` + `reason`
(refunds are negative payment rows — never deleted). Reports (M5) add no
tables: they aggregate orders/payments/ingredients.

## Milestone 6 tables (2026-12-15, migration `0006_backup_notifications_realtime`)

`backup_records` (filename basename only, kind MANUAL/SCHEDULED/
SAFEGUARD/IMPORTED, status SUCCESS only after verification, sha256,
manifest JSON, verified/restored timestamps), `notification_reads`
(unique notification+user), `notification_preferences` (unique
user+type), `realtime_events` (persisted event log for WebSocket resume,
pruned to `REALTIME_EVENT_RETENTION`). `staff_notifications` gains
`entity_type/entity_id`, `target_roles` (JSON), unique `dedupe_key`,
`priority`; `reservations` gains `reminder_sent_at`. The migration also
seeds the new permissions (`notifications.*`, `backups.*`) into existing
roles. Backup archives themselves live in `BACKUP_DIR`, never in the DB
or git.

## Milestone 8 tables (2026-12-15, migration `0007_hardware_setup_email`)

- `print_jobs` — one row per print/drawer attempt: kind
  (RECEIPT/KITCHEN/TEST/CASH_DRAWER), target, status
  (SIMULATED/SENT/FAILED), ticket text, error, order, author, timestamps.
- `products.barcode` — optional unique barcode for POS scanning.
- `app_settings` keys: restaurant profile (`restaurant_*`,
  `setup_completed`), hardware config (`hardware_*`, printer hosts/ports,
  paper width, drawer), report e-mail (`report_email_*`).
