# Changelog

All notable changes to the Restaurant Management System are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added — Locked layout, desktop launcher, public QR tunnel (2026-12-16)

- Layout locked to the viewport: sidebar fixed full-height, only the main
  content scrolls (overscroll contained).
- Single-origin frontend: Vite proxies `/api` and `/ws` to the backend;
  `allowedHosts` accepts tunnel hostnames.
- `scripts/start-rms.ps1` (+ `.bat`, desktop shortcut, icon): starts
  backend/frontend if needed and opens the browser; `-Tunnel` starts a
  Cloudflare quick tunnel (free, no account) so table QR codes work over
  mobile data, and updates `qr_public_base_url` automatically. Quick-tunnel
  URLs change per restart: regenerate QR codes afterwards.

### Added — Waiter tasks: each serveur has his own tasks (2026-12-16)

- "Mes tâches" page (permission `tasks.view`, nav badge): assigned
  tables, QR orders to confirm, READY orders to serve, active orders,
  reservations to seat, unassigned pool to claim. Manager view
  (`tasks.manage`) shows every waiter's tasks with order/table
  assignment and reassignment.
- QR orders auto-route to the table's assigned waiter; targeted
  notification to that waiter (new `target_user_id` on notifications,
  Alembic `0009_waiter_tasks`) plus manager/cashier/kitchen role
  notification. Unassigned QR/READY orders go to the claimable pool.
  Kitchen READY notifies the assigned waiter directly.
- Waiter-created POS orders are assigned to the waiter himself;
  POS groups "Mes tables" first for waiters. Task isolation enforced
  backend-side: a waiter cannot see or act on another waiter's tasks
  (403), manager sees all. Seed: second waiter `waiter2`, tables
  T1-T3/T4-T6 split between the two waiters.
- Fix product images not showing on the PC: Vite dev server now binds
  all interfaces (`host: true`) so both `localhost:5173` and
  `127.0.0.1:5173` serve the page and `/products/*.svg` (previously
  IPv6-localhost only, images broke on the 127.0.0.1 address); product
  `<img>` get an `onError` category-fallback and eager loading.

> Verified 2026-12-16: pytest 78 passed (10 new waiter-task tests:
> isolation, QR routing, claim, reassign, waiter POS order, targeted
> READY notification); Vitest 26 passed; frontend build passed.

### Changed — Design refresh aligned with the ERP (2026-12-16)

- New visual identity matching Bader's ERP: indigo primary, slate
  neutrals (stone/amber palette removed; amber kept only for semantic
  warnings), Inter/system font, `bg-slate-100`, dark `slate-900`
  sidebar (260px) with SVG icons, `rounded-xl/2xl` cards,
  `shadow-soft`/`shadow-lift`, ERP-style login/setup (indigo→slate
  gradient, white `rounded-3xl` card). All emoji removed from the UI;
  new inline SVG icon set (`components/icons.tsx`) and cloche logo
  (`components/Logo.tsx`). Dark/light toggle unchanged.
- Product images: `Product.image_url` (nullable, Alembic
  `0008_product_image_url`, idempotent + backfills the 9 seed
  products; seed also sets/refreshes it on re-seed). Local flat SVG
  illustrations for the 9 seed dishes plus per-category fallbacks in
  `apps/desktop/public/products/` (no external links). Shown in POS
  (large touch cards, cart thumbnails, category pills with icons),
  public QR menu (image cards, big add/quantity buttons) and the
  Products page (thumbnail + editable image field). Public menu API
  now returns `image_url`.

> Verified 2026-12-16: Vitest 23 passed; frontend build passed
> (174 modules, product SVGs copied to `dist/products/`); pytest
> 68 passed; Alembic `0008_product_image_url` head on fresh SQLite
> and on a simulated pre-existing DB (column added + seed image
> backfilled); seed run twice idempotent with images. No visual
> browser check available in this environment.

### Added — Milestone 8 partial: hardware, setup wizard, charts, report e-mail, offline POS (verified 2026-12-15)

- Hardware adapters (`app/services/hardware.py`): printer / cash drawer /
  barcode scanner interfaces; simulated mode by default (jobs recorded
  as `SIMULATED`, never claimed printed), ESC/POS network printer
  (TCP 9100) for receipt + kitchen tickets with drawer kick, print-job
  log with failures visible, product barcode (unique) + POS scan lookup.
  RBAC `hardware.view/print/manage` + audit. See `docs/hardware.md`.
- First-run setup wizard: fresh install creates restaurant profile +
  admin account (roles/permissions, no demo data); refused once any
  user exists. Restaurant profile editable (`restaurant.manage`) and
  used on receipts.
- Dashboard charts from real data: 7-day revenue, orders by status,
  payment methods today, table occupancy, low-stock list (no chart lib).
- Scheduled report e-mail via adapter: simulated outbox (.eml files,
  status `SIMULATED`) by default, SMTP when configured (`SENT` only
  after successful send); daily/weekly schedule in the scheduler,
  send-now endpoint, CSV attachment. RBAC `reports.email`.
- Offline POS queue: order creation queued locally with idempotency key
  when the API is unreachable, sequential sync, 409/422 conflicts listed
  for manager decision, discount orders blocked offline, payments never
  queued; `POST /api/orders` accepts POS idempotency keys.
- Electron packaging config verification (`npm run verify:electron`,
  19 static checks). Alembic `0007_hardware_setup_email`; API version 0.8.0.

> Verified 2026-12-15: pytest 68 passed / 88% coverage; Vitest 23 passed;
> frontend build passed (171 modules); verify:electron 19/19 (static
> only — Windows installer not built/tested); alembic head 0007 on fresh
> SQLite; fresh-DB smoke (setup → login → simulated print → dashboard →
> simulated report e-mail). No real printer/SMTP/Docker/PostgreSQL here.

### Added — Milestone 6 backup/notifications/real-time + Milestone 7 partial (verified 2026-12-15)

- Backups: manual + scheduled (interval/retention settings), consistent
  snapshot (SQLite backup API / `pg_dump`), manifest with SHA-256 and
  per-table row counts, optional Fernet encryption
  (`BACKUP_ENCRYPTION_KEY`). A backup is SUCCESS only after re-opening
  and verifying the archive (CRC, checksum, `integrity_check`, counts);
  failures are recorded, audited and notified. Download + import
  (verified before registration).
- Restore: `backups.restore` permission (SUPER_ADMIN/OWNER by default),
  typed `RESTAURER` confirmation, archive + recorded-checksum
  verification, verified SAFEGUARD copy of the current database before
  overwriting, Alembic upgrade on the restored DB, automatic rollback
  to the safeguard on failure. Drill documented in
  `docs/backup-restore.md`.
- Notifications: QR order, kitchen READY, low stock (downward crossing +
  daily scan), reservation reminders (scheduler, configurable lead),
  backup success/failure/restore. Role-targeted, deduplicated,
  per-user read state and per-user type preferences; French preferences
  UI + manual scan for managers.
- Real-time: persisted event log broadcast over `/ws/events` after
  commit only, role-filtered, first-message JWT auth (token never in
  URL), resume from last event id with resync signal, heartbeat.
  Frontend reconnects with backoff, invalidates React Query caches,
  shows connection status; polling fallback retained.
- Alembic `0006_backup_notifications_realtime` (also seeds new
  permissions into existing roles); French Sauvegardes screen.
- Milestone 7 partial: backend `Dockerfile`, full `docker-compose`
  (backend + PostgreSQL + backup volume), `scripts/migrate_db.py`
  (FK-order copy, reconciliation of counts + money sums, PG sequence
  reset), offline-sync design doc. Docker/PostgreSQL execution not
  verified in this environment.

> Verified 2026-12-15: pytest 54 passed / 87% coverage; Vitest 10 passed;
> frontend build passed (168 modules); alembic head 0006 on fresh
> SQLite; seed twice idempotent; live API smoke OK.

### Added — Milestone 4 cash/customers/delivery/employees + Milestone 5 reports (verified 2026-12-15)

- Cash sessions: open float (single open session), append-only drawer
  movements, payments auto-attached to the open session, close with counted
  cash and server-side Decimal variance, Z-report. Refunds are negative
  payment rows with mandatory reason (`payments.refund`) — financial records
  are never deleted.
- Customers (unique phone, soft delete, order history, total spent) and an
  append-only loyalty ledger: 1 point per full 10 MAD earned once per
  completed order, manual adjust/redeem (`loyalty.adjust`), never negative.
- Delivery zones (fee/minimum/ETA), fee snapshot added to the order total,
  driver assignment restricted to DELIVERY_DRIVER accounts, enforced status
  lifecycle, drivers scoped to their own deliveries.
- Employees with optional login-account creation, audited role changes
  (`users.manage`), shifts with overlap protection, attendance clock-in/out.
- Reports: sales by period/day/product/category/waiter/payment method
  (cancelled excluded, reconciles with raw data), tax by rate, inventory
  valuation; CSV and PDF exports generated server-side.
- Alembic `0005_cash_customers_delivery_employees`; French Caisse / Clients /
  Livraison / Employés / Rapports screens; seed adds `driver` dev user,
  delivery zones, employee profiles, demo customer (idempotent).

> Verified 2026-12-15: pytest 41 passed / 89% coverage; Vitest 5 passed;
> frontend build passed (165 modules); alembic head 0005 on fresh SQLite;
> live API smoke OK. Dashboard charts + scheduled report e-mail deferred.

### Added — QR-code table ordering + comprehensive tests (verified 2026-12-15)

- Signed opaque QR token per table (HMAC-SHA256, only SHA-256 hash stored,
  no sensitive data in URL); regenerate/deactivate/expiry; invalid, expired
  or disabled tokens rejected. Takeaway/menu QR as separate token kind.
- Public mobile menu without account (categories, prices, availability,
  per-item notes); customer orders created on the correct table through the
  shared order service used by POS; prices/products/quantities validated
  server-side (client-sent prices ignored); rate limiting on public endpoints.
- Idempotency keys against duplicate submissions (DB unique constraint for
  concurrent races); secure order-tracking token (hash-only storage).
- Settings: QR ordering on/off, staff confirmation before kitchen, takeaway
  QR on/off, public base URL. Admin screen generates downloadable/printable
  QR PNGs (shown once); staff notifications with unread badge on new QR order.
- Alembic `0004_qr_ordering`; orders gain `source` (POS/QR), idempotency key
  and tracking-token hash.
- Tests: 33 backend pytest (91% coverage), 5 Vitest frontend tests,
  API-level QR E2E incl. stock deduction; see `docs/test-report.md`.
  Playwright browser E2E not run (no browser harness in this environment).

> Verified 2026-12-15: pytest 33 passed / 91% coverage; Vitest 5 passed;
> frontend build passed (160 modules); alembic head 0004 on fresh SQLite.

### Added — Milestone 3 inventory, recipes, suppliers (verified 2026-12-15)

- Ingredients with units, min-stock levels, unit cost (MAD, Decimal) and
  low-stock alerts (also on dashboard); stock movements ledger
  (IN/OUT/ADJUSTMENT/WASTE/ORDER_DEDUCTION/PURCHASE) with mandatory reasons.
- Recipes per product with waste %; server-side recipe cost and margin;
  theoretical vs actual consumption report.
- Automatic ingredient deduction when an order is COMPLETED: atomic,
  idempotent, blocks completion with 409 on insufficient stock unless
  `ALLOW_NEGATIVE_STOCK=true` or an audited `inventory.override` is used.
- Suppliers CRUD; purchase orders with partial/full goods receipt that
  updates stock and weighted-average cost in one transaction.
- POS now selects a real table (floor plan) instead of free-text table number.
- Alembic `0003_inventory_recipes_suppliers`; French Stock / Recettes /
  Fournisseurs & achats screens; dev seed adds `stock` user, demo ingredients
  and recipes (idempotent).

> Verified 2026-12-15: backend `pytest tests/backend -q` → 24 passed;
> frontend `npm run build` → passed (107 modules); alembic head 0003 on
> fresh SQLite.

### Added — Milestone 2 tables & reservations (verified 2026-12-15)

- Dining areas + restaurant tables with status lifecycle
  (FREE/OCCUPIED/RESERVED/BILL_REQUESTED/OUT_OF_SERVICE); creating a dine-in order
  occupies its table, completing/cancelling frees it; freeing a table with an
  active order is rejected.
- Orders gain `table_id`/`waiter_id`; transfer-table, merge orders and split bill
  endpoints with server-side `Decimal` total recomputation (paid orders protected).
- Reservations with overlap/double-booking protection (409), capacity check (422),
  PENDING→CONFIRMED→SEATED flow; seating opens a DRAFT order on the table, and
  items can be added to DRAFT/CONFIRMED orders.
- New permissions `tables.view/manage/assign`, `reservations.view/manage`, wired
  into seed roles; audit entries for every new action.
- Alembic migration `0002_tables_reservations`; French floor-plan (« Plan de
  salle ») and « Réservations » screens in the desktop app.

> Verified 2026-12-15: backend `pytest tests/backend -q` → 18 passed; frontend
> `npm run build` → passed (104 modules); `alembic upgrade head` on fresh SQLite
> → 0002 head.

### Added

- Milestone 1 documentation: `README.md`, `DEVELOPMENT_PLAN.md`, `TASKS.md`,
  `docs/architecture.md`, `docs/database.md`, `docs/user-guide.md`.
- Repository configuration: `.gitignore`, `.env.example` (placeholders only),
  `docker-compose.yml` with PostgreSQL 16 service (backend service lands in the
  Docker/PostgreSQL milestone).

### Added — Milestone 1 core (verified 2026-12-15)

- Backend skeleton (`apps/backend`): FastAPI + SQLAlchemy + SQLite, Argon2id auth,
  RBAC with 8 roles, products, orders with state machine and `Decimal` totals,
  kitchen flow, payments, receipt, dashboard aggregates, audit log, dev seed, pytest.
- Desktop skeleton (`apps/desktop`): Electron + React + TypeScript + Vite + Tailwind
  with login, POS, kitchen, payment/receipt and dashboard screens.

> Verified 2026-12-15: backend `pytest tests/backend -q` → 12 passed; frontend
> `npm run build` → passed (102 modules). Windows installer not yet built/tested.

## [0.1.0] — Milestone 1 (planned)

First usable core workflow: Products → Orders → Kitchen → Payment → Receipt,
with Argon2id + RBAC auth, SQLite development database, separated dev seed,
basic real-data dashboard and audit log.

### Not included in 0.1.0

Tables/reservations, inventory/recipes/suppliers, cash sessions, customers, delivery,
employees, reports/BI, backup, WebSockets, offline sync, PostgreSQL production
deployment, Windows installer, printer hardware integration.
