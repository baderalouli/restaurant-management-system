# Tasks — Restaurant Management System

Checklist by milestone. Rule: a box is checked only after the item is implemented
**and verified** (test run, build, or manual check recorded). Documentation tasks are
checked when the file exists; code tasks stay unchecked until the maintainer verifies.

## Milestone 1 — Core workflow

### Documentation & skeleton

- [x] `README.md` — project, stack, honest M1 status, quickstart, dev seed table
- [x] `DEVELOPMENT_PLAN.md` — milestones, decisions, risks, definition of done
- [x] `TASKS.md` — this checklist
- [x] `CHANGELOG.md` — 0.1.0 / Unreleased entry
- [x] `docs/architecture.md` — modules, API contract, state machine, security
- [x] `docs/database.md` — M1 tables, Decimal money, seed separation, PostgreSQL path
- [x] `docs/user-guide.md` — guide utilisateur français (M1)
- [x] `.gitignore`, `.env.example`, `docker-compose.yml` (PostgreSQL only)
- [x] Backend skeleton `apps/backend` (FastAPI app factory, config, DB session)
- [x] Desktop skeleton `apps/desktop` (Electron + React + TS + Vite + Tailwind)

### Auth & RBAC

- [x] User model + Argon2id password hashing (no plain text anywhere)
- [x] Login endpoint issuing JWT; current-user endpoint
- [x] 8 roles: `SUPER_ADMIN`, `OWNER`, `MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`,
      `INVENTORY_MANAGER`, `DELIVERY_DRIVER`
- [x] Backend RBAC dependency applied to every protected endpoint (default deny)
- [x] Negative tests: wrong role → 403, no token → 401

### Products

- [x] Product CRUD (name, price MAD as `Decimal`, category, active flag)
- [x] Soft delete (`deleted_at`); deleted products excluded from POS lists
- [x] Role rules: create/update/delete restricted (manager and above)

### Orders & kitchen

- [x] Order + order items models; line totals and order totals server-side `Decimal`
- [x] Tax and discount handling with one documented rounding policy
- [x] State machine `DRAFT → CONFIRMED → SENT_TO_KITCHEN → PREPARING → READY →
      SERVED → COMPLETED`, `CANCELLED` from allowed states only
- [x] Invalid transition rejected (tested); cancellation requires reason + role
- [x] Kitchen queue view (sent/preparing) with advance actions

### Payment & receipt

- [x] Payment model (cash/card/mixed, partial + split payments, overpayment rejected)
- [x] Payment status tracked (UNPAID/PARTIAL/PAID); SERVED→COMPLETED stays explicit
- [x] Receipt endpoint/view: items, totals, tax, payments, timestamp
- [x] Receipt printable from the desktop app

### Dashboard & audit

- [x] Dashboard endpoint with real aggregates (today's revenue, order counts by status)
- [x] Dashboard UI bound to API data only (honest empty states)
- [x] Audit log model + writes on login, transitions, payment, cancellation
- [x] Audit read endpoint restricted to `SUPER_ADMIN`/`OWNER`/`MANAGER`

### Seed, tests, verification

- [x] `python -m app.seed` idempotent, DEV ONLY accounts (5 seeded users; 8 roles defined) + sample products
- [x] Seed kept separate from schema/migrations; never auto-runs in production
- [x] pytest: auth, RBAC, products, order totals, transitions, payment, dashboard, audit
- [x] `pytest` run recorded (pass count) in this file / changelog
- [x] Frontend `npm run build` verified and recorded
- [ ] README quickstart followed from scratch on a clean checkout (pending first push/clone)


> Verification 2026-12-15: `pytest tests/backend -q` → **12 passed**; `npm run build` (apps/desktop) → **passed** (102 modules). Seed run twice idempotent; `/api/health` OK.
## Later milestones — backlog by module

Grouped from the full specification (sections 5–26). Nothing here is started until its
milestone begins; see `DEVELOPMENT_PLAN.md` for sequencing.

### Milestone 2 — Tables & reservations (§ tables, reservations) ✅ verified 2026-12-15

- [x] Dining areas and tables; table status lifecycle
      (FREE/OCCUPIED/RESERVED/BILL_REQUESTED/OUT_OF_SERVICE, auto-occupy/free from orders)
- [x] Assign/transfer order to table; merge and split bills
      (totals recomputed server-side; paid orders cannot merge/split)
- [x] Reservations CRUD, overlap/double-booking protection, seat → open order
      (capacity check, PENDING→CONFIRMED→SEATED/CANCELLED/NO_SHOW)
- [x] Waiter assignment per table/order (`tables.assign` / `tables.manage` / `reservations.*` RBAC + audit)
- [x] Alembic migration `0002_tables_reservations`; French floor-plan + reservations UI

> Verification 2026-12-15: `pytest tests/backend -q` → **18 passed** (12 M1 + 6 M2);
> `npm run build` → **passed** (104 modules); `alembic upgrade head` on a fresh
> SQLite DB → `0002_tables_reservations (head)` with all tables present.

### Milestone 3 — Inventory, recipes, suppliers (§ inventory, recipes, suppliers) ✅ verified 2026-12-15

- [x] Ingredients/stock items, units of measure, minimum stock levels
- [x] Stock movements ledger (IN/OUT/ADJUSTMENT/WASTE/ORDER_DEDUCTION/PURCHASE) with reasons
- [x] Recipes / bill of materials per product (waste %); cost + margin Decimal;
      theoretical vs actual consumption endpoint
- [x] Automatic deduction on order completion (atomic, idempotent);
      insufficient stock blocks completion (409) unless `ALLOW_NEGATIVE_STOCK`
      or audited `inventory.override`; POS table selection wired to real tables
- [x] Low-stock alerts (+ dashboard); suppliers CRUD; purchase orders
      DRAFT→SENT→PARTIALLY_RECEIVED→RECEIVED; goods receipt updates stock +
      weighted-average cost transactionally
- [x] Alembic migration `0003_inventory_recipes_suppliers`; French Stock /
      Recettes / Fournisseurs & achats screens; RBAC `inventory.*`/`recipes.*`/
      `suppliers.*`/`purchases.*` + audit

> Verification 2026-12-15: `pytest tests/backend -q` → **24 passed** (18 + 6 M3);
> `npm run build` → **passed** (107 modules); `alembic upgrade head` on fresh
> SQLite → `0003_inventory_recipes_suppliers (head)`; seed run twice idempotent
> (6 users, 10 ingredients, 13 recipe items).

### Milestone 3.5 — QR-code ordering + test suite ✅ verified 2026-12-15

- [x] Signed unique QR token per table (HMAC, hash-only storage, no data in URL);
      regenerate invalidates old, deactivate, optional expiry; invalid/expired/
      disabled rejected (404/403)
- [x] Public mobile menu (no account): categories, prices, availability,
      per-item notes/customization
- [x] Customer order on correct table via shared order service (POS logic);
      server-side price/product/quantity/availability validation; manipulated
      client prices ignored; rate limiting
- [x] Idempotency key (duplicate returns original; DB unique constraint guards
      concurrent submissions); secure tracking token (hash-only, status polling)
- [x] Settings: QR on/off, staff confirmation before kitchen on/off,
      takeaway/menu QR on/off, public base URL
- [x] Admin QR screen: generate/regenerate/deactivate, downloadable PNG,
      print; staff notifications (unread badge + page) on new QR order;
      QR badge on orders
- [x] Tests: 9 QR backend tests incl. security/failure/E2E; Vitest cart tests;
      coverage measured (91% backend); docs/test-report.md

> Verification 2026-12-15: `pytest tests/backend -q` → **33 passed**, coverage
> **91%**; `npm test` → **5 passed**; `npm run build` → **passed**
> (160 modules); alembic head `0004_qr_ordering` on fresh SQLite.
> Playwright browser E2E not run (no browser harness here) — API-level E2E instead.

### Milestone 4 — Cash, customers, delivery, employees ✅ verified 2026-12-15

- [x] Cash sessions: open float (one open session, 409 on second), append-only
      movements (IN/OUT/EXPENSE/WITHDRAWAL), payments auto-attached to the open
      session, close with counted cash + server-side variance, Z-report;
      closed session cannot be closed/moved again (409)
- [x] Refunds as negative payment rows with mandatory reason + `payments.refund`
      (financial records never deleted); order shows REFUNDED state
- [x] Customers: CRUD (unique phone, soft delete), order history + total spent,
      loyalty ledger (append-only): earn 1 pt / full 10 MAD on order completion
      (once per order), manual adjust/redeem with `loyalty.adjust`, no negative
- [x] Delivery: zones (fee/min order/ETA), fee snapshot added to order total
      (Decimal recalc), driver assignment (DELIVERY_DRIVER role enforced),
      status flow PENDING→ASSIGNED→PICKED_UP→ON_THE_WAY→DELIVERED (+FAILED/
      CANCELLED), drivers only see/act on their own deliveries
- [x] Employees: profiles, optional login account creation (`users.manage`),
      role changes audited, shifts with overlap protection, attendance
      clock-in/out (double clock-in 409, worked minutes computed)
- [x] Alembic `0005_cash_customers_delivery_employees`; French Caisse / Clients /
      Livraison / Employés screens; seed adds `driver` user, zones, employees

### Milestone 5 — Reports & BI (§ reports, BI) ✅ verified 2026-12-15

- [x] Sales reports by period/day/product/category/waiter/payment method
      (cancelled orders excluded; reconciles exactly with orders/payments)
- [x] Tax report (base + tax by rate); inventory valuation + low-stock report
- [x] CSV + PDF export (real files, figures inside); French Rapports screen
- [x] Dashboard charts (7-day revenue, orders by status, payment methods,
      table occupancy — real API data, no chart lib); scheduled report
      e-mail via adapter (simulated outbox default, SMTP when configured;
      SIMULATED never reported as sent) — done in M8 session

> Verification 2026-12-15 (M4+M5): `pytest tests/backend -q --cov=app` →
> **41 passed** (33 + 6 M4 + 2 M5), coverage **89%**; `npm test` → **5 passed**;
> `npm run build` → **passed** (165 modules); alembic head
> `0005_cash_customers_delivery_employees` on fresh SQLite; seed run twice
> idempotent (7 users, 7 employees, 2 zones); live uvicorn smoke (health,
> cash current, customers, reports) OK.

### Milestone 6 — Backup, notifications, real-time (§ backup, notifications) ✅ verified 2026-12-15

- [x] Manual + scheduled backup (interval/retention settings, optional
      Fernet encryption); archive verified (zip CRC, manifest, SHA-256,
      integrity_check, row counts) before SUCCESS; failures recorded +
      notified; download/import; restore drill documented
      (`docs/backup-restore.md`)
- [x] Restore: `backups.restore` (SUPER_ADMIN/OWNER) + typed `RESTAURER`
      confirmation + archive/checksum verification + verified SAFEGUARD
      copy of current DB first + Alembic upgrade + automatic rollback to
      safeguard on failure; audit + notification in restored DB
- [x] Notifications: QR order, kitchen READY, low stock (crossing + daily
      scan), reservation reminders (scheduler scan), backup events;
      role-targeted, deduplicated, per-user read state + preferences
- [x] WebSockets `/ws/events`: first-message JWT auth, role-filtered
      persisted events, resume from last event id, resync signal,
      heartbeat; frontend reconnect backoff + query invalidation +
      connection indicator; polling fallback kept (kitchen 5 s,
      notifications 15 s)
- [x] Alembic `0006_backup_notifications_realtime` (+ permission seeding
      for existing DBs); French Sauvegardes screen + notification
      preferences; RBAC `notifications.*`/`backups.*` + audit

> Verification 2026-12-15: `pytest tests/backend -q --cov=app` →
> **54 passed** (41 + 12 M6 + 1 M7 migration), coverage **87%**;
> `npm test` → **10 passed**; `npm run build` → **passed** (168 modules);
> alembic head `0006_backup_notifications_realtime` on fresh SQLite;
> seed twice idempotent; live uvicorn smoke (health, backup create,
> notifications) OK. PostgreSQL backup path implemented, not executed
> (no PostgreSQL here).

### Milestone 7 — PostgreSQL, Docker, offline (§ deployment, offline) — partial 2026-12-15

- [x] SQLite → PostgreSQL data migration script
      (`scripts/migrate_db.py`: FK-order copy, non-empty target refusal,
      row-count + money-sum reconciliation, PG sequence reset) —
      tested SQLite→SQLite; PostgreSQL target **not executed** here
- [x] Backend `Dockerfile` (migrations at start, pg client tools,
      non-root, healthcheck); full `docker-compose` (backend +
      PostgreSQL + backup volume) — written, **not executed** (no Docker
      in this environment); verify on first deployment
- [x] Offline POS design (`docs/offline-sync-design.md`): queue rules,
      idempotency, conflict handling, blocked operations
- [ ] Run compose on a Docker host; migrate a real DB to PostgreSQL and
      reconcile; validate PG backup/restore path
- [x] Offline POS queue implementation (localStorage queue, idempotency
      key per order, sequential sync, 409/422 conflict list + abandon,
      discount orders blocked offline, payments never queued) + POS
      idempotency on `POST /api/orders` — done in M8 session
- [ ] Offline disconnect drill on real terminals; IndexedDB migration if
      queue volume grows; offline transitions/payments (by design blocked)

### Milestone 8 — Installer & hardware (§ desktop packaging, printing) — partial 2026-12-15

- [x] Printer/cash-drawer/barcode adapter interfaces + simulated mode
      (default, jobs recorded `SIMULATED`); ESC/POS network printer
      (TCP 9100, receipt + kitchen tickets, drawer kick); print job log;
      product barcode (unique) + POS scan lookup; RBAC
      `hardware.view/print/manage` + audit (`docs/hardware.md`)
- [x] First-run setup wizard (restaurant profile + admin creation on
      fresh install only, 409 afterwards; no demo data); restaurant
      profile settings used on receipts
- [x] Electron packaging config verification script
      (`npm run verify:electron`, 19 static checks: NSIS target, files,
      contextIsolation/nodeIntegration/sandbox, minimal preload, dist)
- [ ] Windows installer build/test on clean Windows; auto-update
      strategy; code signing decision — **not built here, not claimed**
- [ ] Real printer/drawer/scanner test on target hardware
- [ ] Production hardening pass; training documentation beyond user guide

> Verification 2026-12-15 (M8 + deferred M5/M7): `pytest --cov=app` →
> **68 passed**, coverage **88%**; `npm test` → **23 passed**;
> `npm run build` → **passed** (171 modules); `verify:electron` →
> **19/19 PASS** (static only); alembic head
> `0007_hardware_setup_email` on fresh SQLite; fresh-DB smoke:
> setup wizard initialize → login → simulated test print → dashboard
> charts data → report e-mail SIMULATED with .eml in outbox.
> No real printer/SMTP/Docker/PostgreSQL/Windows build executed here.

### Design refresh (2026-12-16)

- [x] ERP-aligned design: indigo/slate palette, Inter/system, dark
      slate-900 sidebar with SVG icons, rounded-2xl cards,
      shadow-soft/lift, gradient login/setup, cloche logo, no emoji
- [x] Product images end-to-end: `image_url` column + Alembic 0008
      (idempotent, seed backfill), local SVG illustrations (9 dishes
      + category fallbacks), POS/menu public/Products display
- [x] Verified: Vitest 23, build OK (174 modules), pytest 68,
      alembic 0008 fresh + upgrade-from-existing SQLite, seed ×2

### Waiter tasks (2026-12-16)

- [x] Mes tâches par serveur (tables, QR à confirmer, prêts à servir,
      commandes actives, réservations, pool non assigné à prendre)
- [x] QR routé vers le serveur de la table + notification ciblée;
      READY notifie le serveur assigné; isolation testée (403)
- [x] Vue manager toutes tâches + assignation/réassignation
- [x] Commande POS créée par le serveur assignée à lui-même
- [x] Fix images produits PC (Vite host:true, onError fallback)
- [x] Verified: pytest 78, Vitest 26, build OK

### Cross-cutting (every milestone)

- [ ] RBAC + audit on every new endpoint; negative tests
- [ ] French UI strings; MAD formatting; `Africa/Casablanca` display timezone
- [ ] Update README status, this checklist and CHANGELOG in the same change
