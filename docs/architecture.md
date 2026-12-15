# Architecture — Restaurant Management System

## Overview

Modular monolith: one FastAPI backend split into internal modules, one Electron/React
desktop client, one relational database (SQLite in development, PostgreSQL 16 in
production). The client is a thin UI over the REST API — all business rules (totals,
state transitions, permissions) live and are enforced on the backend, so a second
client (LAN tablet, future mobile app) cannot bypass them.

```text
┌─────────────────────────────┐        HTTPS/HTTP (LAN)        ┌──────────────────────────────┐
│  Electron desktop app       │  ───────────────────────────▶  │  FastAPI backend (monolith)  │
│  React + TS + Vite +        │   REST JSON, JWT bearer        │  auth · products · orders    │
│  Tailwind, contextIsolation │  ◀───────────────────────────  │  kitchen · payments ·        │
└─────────────────────────────┘                                │  dashboard · audit           │
                                                               └──────────────┬───────────────┘
                                                                              │ SQLAlchemy
                                                               ┌──────────────▼───────────────┐
                                                               │ SQLite (dev) /               │
                                                               │ PostgreSQL 16 (production)   │
                                                               └──────────────────────────────┘
```

## Module map (Milestone 1)

| Module | Responsibility |
|---|---|
| `auth` | Login, JWT issuing/validation, Argon2id hashing, RBAC dependency, current user |
| `users` | User accounts and role assignment (admin/manager surfaces) |
| `products` | Product/category CRUD, prices in MAD, soft delete |
| `orders` | Order + items, `Decimal` totals, state machine, cancellation |
| `kitchen` | Kitchen queue queries and preparation transitions (views over orders) |
| `payments` | Payment recording, change calculation, receipt data |
| `dashboard` | Aggregates from real orders/payments (today's revenue, counts by status) |
| `audit` | Append-only audit entries + restricted read endpoint |
| `core` | Config (env), DB session, security primitives, error handling, money helpers |
| `seed` | Dev-only seed script, separated from schema/migrations |

Future modules (later milestones, same monolith): `tables`, `reservations`,
`inventory`, `recipes`, `suppliers`, `cash`, `customers`, `delivery`, `employees`,
`reports`, `notifications`, `backup`, realtime (WebSockets).

## Roles & permissions (RBAC)

8 roles: `SUPER_ADMIN`, `OWNER`, `MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`,
`INVENTORY_MANAGER`, `DELIVERY_DRIVER`.

Indicative Milestone 1 permission matrix (backend is the source of truth; every
endpoint declares its roles explicitly, default deny):

| Action | SUPER_ADMIN | OWNER | MANAGER | CASHIER | WAITER | KITCHEN | INVENTORY_MANAGER | DELIVERY_DRIVER |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Manage users/roles | ✓ | ✓ | – | – | – | – | – | – |
| Create/edit/delete products | ✓ | ✓ | ✓ | – | – | – | view | – |
| Create/edit orders | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – |
| Send to kitchen | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – |
| Kitchen transitions (preparing/ready) | ✓ | ✓ | ✓ | – | – | ✓ | – | – |
| Serve / complete | ✓ | ✓ | ✓ | ✓ | ✓ | – | – | – |
| Take payment / receipt | ✓ | ✓ | ✓ | ✓ | – | – | – | – |
| Cancel order | ✓ | ✓ | ✓ | – | – | – | – | – |
| Dashboard | ✓ | ✓ | ✓ | limited | – | – | – | – |
| Audit log read | ✓ | ✓ | ✓ | – | – | – | – | – |

## API contract summary (Milestone 1)

Base: `http://localhost:8000` in development (`VITE_API_URL` on the client).
JSON in/out; money serialised as strings or numbers with 2-decimal `Decimal` semantics
— clients must not recompute totals. Errors: `401` unauthenticated, `403` forbidden
role, `404` not found, `409`/`422` invalid state transition or validation error.

| Method & path | Purpose | Roles (indicative) |
|---|---|---|
| `GET /api/health` | Health check | public |
| `POST /api/auth/login` | Username + password → JWT access token | public |
| `GET /api/auth/me` | Current user + roles/permissions | any authenticated |
| `POST /api/auth/logout` | Revoke current token | any authenticated |
| `POST /api/auth/change-password` | Change own password | any authenticated |
| `GET /api/categories` | List product categories | `products.view` |
| `POST /api/categories` | Create category | `products.manage` |
| `GET /api/products` | List products (POS) | `products.view` |
| `POST /api/products` | Create product | `products.manage` |
| `GET /api/products/{id}` | Product detail | `products.view` |
| `PUT /api/products/{id}` | Update product | `products.manage` |
| `DELETE /api/products/{id}` | Soft-delete product | `products.manage` |
| `GET /api/orders?status=…` | List orders, optional status filter (kitchen queue = `SENT_TO_KITCHEN` / `PREPARING`) | `orders.view` |
| `POST /api/orders` | Create order with items (starts `DRAFT`) | `orders.create` |
| `GET /api/orders/{id}` | Order detail with items and totals | `orders.view` |
| `POST /api/orders/{id}/transition` | Advance state machine (`{ "to_status": "CONFIRMED" }`); cancellation is `to_status: "CANCELLED"` + mandatory `reason` | per transition (see matrix); cancel needs `orders.cancel` |
| `POST /api/orders/{id}/payments` | Record payment (method, amount) → change due | `payments.create` |
| `GET /api/orders/{id}/receipt` | Receipt data (items, totals, tax, payment, change) | staff with order/payment access |
| `GET /api/dashboard/summary` | Today's revenue/orders, average order value, active orders, popular products | `dashboard.view` |
| `GET /api/audit` | Audit entries | `audit.view` |

Exact paths/payloads are defined by the backend implementation and its OpenAPI schema
(`/docs` when enabled); this table is the contract the frontend is built against and
must be updated in the same change as any endpoint change.

## Order state machine

```mermaid
stateDiagram-v2
    [*] --> DRAFT
    DRAFT --> CONFIRMED: confirm
    DRAFT --> CANCELLED: cancel (manager+)
    CONFIRMED --> SENT_TO_KITCHEN: send to kitchen
    CONFIRMED --> CANCELLED: cancel (manager+)
    SENT_TO_KITCHEN --> PREPARING: kitchen starts
    SENT_TO_KITCHEN --> CANCELLED: cancel (manager+, reason)
    PREPARING --> READY: kitchen done
    READY --> SERVED: served to customer
    SERVED --> COMPLETED: payment recorded
    COMPLETED --> [*]
    CANCELLED --> [*]
```

Rules:

- Only the transitions drawn above are legal; anything else is rejected by the backend.
- `COMPLETED` requires a recorded payment covering the order total.
- `CANCELLED` requires a manager-or-above role and a reason; it is terminal.
- Every transition writes an audit entry (actor, from → to, timestamp).
- Editing items is allowed in `DRAFT` (and, if implemented, `CONFIRMED` before sending
  to kitchen); after `SENT_TO_KITCHEN` the kitchen copy must not silently change.

## Security decisions

- **Password hashing: Argon2id** (via a maintained library, e.g. `argon2-cffi` /
  passlib Argon2). No MD5/SHA/bcrypt-legacy, no plain text, passwords never logged.
- **Sessions:** JWT access tokens signed with `SECRET_KEY` from the environment
  (`.env`, never committed; `.env.example` holds placeholders only), with server-side
  token revocation on logout (`revoked_tokens`).
- **RBAC enforced on the backend** on every endpoint (default deny). Hiding UI
  elements per role is usability, not security.
- **Electron hardening:** `contextIsolation: true`, `nodeIntegration: false`,
  `sandbox` where compatible; any native capability goes through a minimal,
  explicit preload bridge. The renderer holds no secrets beyond the user's JWT.
- **Input validation** with Pydantic schemas on every endpoint; money fields parsed
  as `Decimal`, quantities as positive integers/decimals per unit.
- **Audit log** is append-only from the application's perspective: no update/delete
  endpoints for audit entries.
- **Dev seed accounts are DEV ONLY** and must be removed/changed before production;
  the seed script never runs automatically outside development.

## Data model

Milestone 1 entities: `users`, `products` (+ categories), `orders`, `order_items`,
`payments`, `audit_logs`. Detail in `docs/database.md`.

Future entities (later milestones): `tables`, `reservations`, `ingredients`,
`stock_movements`, `recipes`/`recipe_items`, `suppliers`, `purchase_orders`,
`cash_sessions`, `customers`, `deliveries`, `employees`/`shifts`, `notifications`,
`backups`. They attach to the M1 core (orders/products/users) without changing its
contracts.

## Cross-cutting conventions

- Language: French UI; code, API fields and docs in English. Currency: MAD.
- Timestamps stored in UTC, displayed in `Africa/Casablanca`.
- Soft delete (`deleted_at`) for business entities; hard delete only for dev data.
- Pagination on list endpoints; no unbounded queries.
- No fake data in production views — honest empty states.

## Milestone 3 — inventory module

`app/services/inventory.py` owns stock logic: `apply_movement` (ledger +
negative-stock guard), `recipe_cost` (Decimal cost/margin incl. waste %),
`deduct_for_order` (atomic, idempotent, shortage check before any movement).
Order completion (`SERVED → COMPLETED`) calls deduction in the same
transaction; insufficient stock returns 409 and the order stays SERVED.
Purchase receipt validates all lines before applying any, then updates stock
and weighted-average cost. RBAC: `inventory.view/manage/adjust/override`,
`recipes.view/manage`, `suppliers.view/manage`, `purchases.view/manage`
(INVENTORY_MANAGER has all except override; override is manager-and-above).

## Milestone 3.5 — QR ordering

`app/services/qr.py`: signed opaque tokens (`qr_<random>.<hmac>`, only the
SHA-256 hash is stored; regenerate deactivates predecessors), settings in
`app_settings`, in-memory rate limiting for public endpoints.
`app/services/orders.py` is the single order-creation path shared by POS and
QR (server-side Decimal totals; client prices never read). Public endpoints
(`/api/public/menu`, `/api/public/orders`, `/api/public/orders/{tracking}`)
are token-bound and unauthenticated; tracking uses a separate secret token
(hash-only). Idempotency keys are unique in DB, so concurrent duplicate
submissions resolve to one order. New QR orders create a `staff_notifications`
row. RBAC: `qr.view` (cashier/waiter+), `qr.manage` (manager+).

## Milestones 4–5 — operations + reports

`app/api/routes/operations.py` (cash, customers/loyalty, delivery, employees)
+ `app/services/operations.py` (expected-cash computation: float + CASH
payments incl. negative refunds + IN − OUT/EXPENSE/WITHDRAWAL movements;
loyalty earning 1 pt/10 MAD once per completed order, ledger-guarded).
Payments auto-attach to the single OPEN cash session when one exists.
Delivery fee is snapshotted from the zone onto `orders.delivery_fee` and
included in `recalc_order`. Drivers are scoped to their own deliveries.
`app/api/routes/reports.py` aggregates orders/payments (cancelled excluded)
for sales/tax reports and ingredients for valuation; CSV (UTF-8 BOM, `;`)
and a dependency-free minimal PDF are generated server-side. RBAC:
`cash.*`, `payments.refund`, `customers.*`, `loyalty.adjust`, `delivery.*`,
`employees.*`, `shifts.*`, `attendance.*`, `reports.view` — all audited.

## Milestone 6 — backup, notifications, real-time

`app/services/backup.py`: consistent snapshot (SQLite backup API /
`pg_dump`), manifest + SHA-256, archive re-opened and verified before a
backup may be SUCCESS; optional Fernet encryption
(`BACKUP_ENCRYPTION_KEY`); retention pruning (never safeguards, never the
last success). Restore (`backups.restore`, SUPER_ADMIN/OWNER default)
requires typed confirmation, verifies the archive and its recorded
checksum, takes a verified SAFEGUARD backup of the current DB first,
runs Alembic `upgrade head`, and rolls back to the safeguard on failure.
Import endpoint registers externally produced archives after the same
verification. See `docs/backup-restore.md`.

`app/services/notifications.py`: role-targeted, deduplicated
(`dedupe_key` unique) staff notifications with per-user read state
(`notification_reads`) and per-user type preferences. Generated for QR
orders, kitchen READY, low-stock downward crossing + daily scan,
reservation reminders (scheduler scan, lead configurable), backup
success/failure/restore. RBAC: `notifications.view` (all staff),
`notifications.manage` (manager+, manual scan).

`app/services/realtime.py` + `app/api/routes/realtime.py`: events are
persisted in `realtime_events` in the business transaction and broadcast
over `/ws/events` only after commit (`after_commit`), filtered by role.
Clients authenticate with a first message (token never in URL), resume
from their last event id, and fall back to REST polling when disconnected
(kitchen 5 s, notifications 15 s). `app/services/scheduler.py` runs the
scans + scheduled backups in the FastAPI lifespan.

## Milestone 8 partial — hardware, setup, charts, e-mail, offline

- Hardware behind adapters (`services/hardware.py`): simulated default,
  ESC/POS network printer, drawer kick, barcode validation; every
  attempt is a `print_jobs` row (SIMULATED/SENT/FAILED).
- Setup wizard only on empty DB (no users): creates roles/permissions +
  admin + restaurant profile, no demo data; profile in `app_settings`.
- Report e-mail behind an adapter: simulated outbox default, SMTP when
  configured; scheduler sends daily/weekly when due.
- Offline POS queue (frontend localStorage + server idempotency keys);
  see `docs/offline-sync-design.md` and `docs/hardware.md`.
