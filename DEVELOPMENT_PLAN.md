# Development Plan — Restaurant Management System

Production target: a desktop RMS (Electron + React/TypeScript) backed by a FastAPI API,
usable daily by non-technical restaurant staff in Morocco (French UI, MAD currency),
with POS, kitchen flow, tables, inventory, cash, customers, reservations, delivery,
employees, reports/BI, notifications, audit, backup and offline resilience.

This plan sequences that scope into milestones. Each milestone must be usable and
verified before the next one starts — no milestone is "done" on the basis of code
existing alone.

## Architecture decisions (summary)

Full detail in `docs/architecture.md` and `docs/database.md`.

1. **Modular monolith backend.** One FastAPI application, internally split by module
   (auth, products, orders, kitchen, payments, dashboard, audit, then tables, inventory,
   etc.). No microservices: a single restaurant does not need them, and a monolith keeps
   transactions (order + payment + stock) simple and atomic.
2. **Desktop shell = Electron**, renderer = React + TypeScript + Vite + Tailwind.
   `contextIsolation: true`, `nodeIntegration: false`; the renderer talks to the API
   over HTTP like any web client. The same frontend can later be served on the LAN
   (e.g. a kitchen tablet) without a rewrite.
3. **SQLite for development, PostgreSQL 16 for production.** SQLAlchemy models must stay
   portable: no SQLite-only types/functions in application code. Migration path in
   `docs/database.md`.
4. **Money is `Decimal`, end to end.** Prices, tax, discounts, totals and payments are
   `Decimal` in Python and `NUMERIC` in PostgreSQL. Totals are always recomputed
   server-side; the client never dictates a total.
5. **Argon2id + JWT + backend-enforced RBAC.** 8 roles: `SUPER_ADMIN`, `OWNER`,
   `MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`, `INVENTORY_MANAGER`, `DELIVERY_DRIVER`.
   Every endpoint declares its allowed roles; UI visibility is cosmetic only.
6. **Explicit order state machine.** `DRAFT → CONFIRMED → SENT_TO_KITCHEN → PREPARING →
   READY → SERVED → COMPLETED`, `CANCELLED` from defined states only. Invalid
   transitions are rejected by the backend (409/422), never silently applied.
7. **Seed separated from schema.** `python -m app.seed` creates dev users/sample data;
   it is idempotent, clearly labelled DEV ONLY, and never runs automatically in production.
8. **Audit log from day one.** Sensitive actions (login, transitions, payments,
   cancellations, role changes) write an append-only audit entry with actor, action,
   entity and timestamp.
9. **Offline is a designed feature, not an afterthought** — but it lands in its own
   milestone (see risks). Milestone 1 assumes the API is reachable on the local network.

## Milestones

### Milestone 1 — Core workflow (this session)

Scope:

- Skeleton: `apps/backend` (FastAPI/SQLAlchemy/SQLite), `apps/desktop`
  (Electron/React/TS/Vite/Tailwind), root docs and configuration.
- Auth: Argon2id hashing, login/logout, JWT, RBAC with the 8 roles above.
- Products: CRUD (name, price MAD, category, active flag), soft delete.
- Orders: create with line items, server-side `Decimal` totals, state machine
  transitions, cancellation rules.
- Kitchen view: orders in `SENT_TO_KITCHEN`/`PREPARING`, advance to `READY`.
- Payment: record payment against an order (cash/card, amount, change due),
  order completion, printable receipt data/view.
- Basic dashboard from real data (today's orders, revenue, orders by status).
- Audit log entries + read endpoint (restricted roles).
- Dev seed (separate script), pytest suite for auth/RBAC/orders/payments,
  frontend production build verified.

Out of scope: tables, reservations, inventory, cash sessions, customers, delivery,
employees, reports/BI, backup, WebSockets, PostgreSQL deployment, installer.

Definition of done:

- [ ] Backend starts with the README commands; seed creates the 8 dev role accounts.
- [ ] Login works per role; a role without permission gets 403 from the API (tested).
- [ ] Full flow demonstrable: create product → order → confirm → send to kitchen →
      preparing → ready → served → pay → receipt → completed.
- [ ] Invalid transitions and underpayment are rejected (tested).
- [ ] Totals match hand-computed `Decimal` expectations, incl. tax/discount (tested).
- [ ] Dashboard figures come from the API/database, not constants.
- [ ] Audit entries exist for login, transitions, payment, cancellation.
- [ ] `pytest` passes; `npm run build` succeeds. Results recorded in `TASKS.md`.

### Milestone 2 — Tables & reservations

Scope: dining areas/tables, table status (free/occupied/reserved/bill requested),
assign order to table, merge/split bill basics, reservations (date/time, party size,
customer name/phone, status), waiter assignment.

Definition of done: table map reflects live order state; a reservation can be created,
confirmed, seated (creates/opens an order) and cancelled; double-booking a table for
overlapping reservations is rejected (tested); RBAC + audit cover the new endpoints.

**Status: ✅ DONE 2026-12-15** — 18 pytest passed (6 new M2 tests), frontend build
passed (104 modules), Alembic `0002_tables_reservations` verified on fresh SQLite.
Next: Milestone 3 (inventory, recipes, suppliers) — **DONE 2026-12-15**, then QR-code ordering (added by Bader), then Milestone 4.

### Milestone 3 — Inventory, recipes, suppliers

Scope: ingredients/stock items, units, stock movements, recipes (bill of materials per
product), automatic stock deduction on order completion (configurable), low-stock
alerts, suppliers, purchase orders and goods receipt.

Definition of done: completing an order deducts recipe quantities atomically (tested,
including insufficient-stock behaviour); stock history is fully traceable via movements;
purchase receipt increases stock and records cost; no negative stock without an explicit,
audited override.

**Status: ✅ DONE 2026-12-15** — 24 pytest passed (6 new M3 tests), frontend build
passed (107 modules), Alembic `0003_inventory_recipes_suppliers` verified.
Next: QR-code table ordering — **DONE 2026-12-15** (33 pytest, 91% coverage), then Milestone 4.

### Milestone 3.5 — QR-code table ordering (added 2026-12-15)

Scope: signed unique QR token per table (regenerate/deactivate, no sensitive data
in URL), public mobile menu (no account), customer order creation on the correct
table through the existing order logic, backend price/product validation,
idempotency, settings (on/off, staff confirmation before kitchen, takeaway QR),
printable QR codes, staff notification, secure status tracking, comprehensive
tests (backend + frontend Vitest + API-level E2E).

**Status: ✅ DONE 2026-12-15** — 33 pytest passed (91% coverage), 5 Vitest
passed, build passed (160 modules), Alembic `0004_qr_ordering`.
Next: Milestone 4 (cash, customers, delivery, employees) — **DONE 2026-12-15**, then Milestone 5 reports — **DONE 2026-12-15**.

### Milestone 4 — Cash, customers, delivery, employees

Scope: cash register sessions (open with float, close with counted cash, variance,
Z-report), customers (contact, order history, loyalty points basics), delivery
(orders, driver assignment, status, delivery fee), employees (profiles, roles,
shifts/attendance basics).

Definition of done: a cash session cannot be closed twice and its variance is computed
server-side (tested); delivery order lifecycle is enforced by its state machine;
employee role changes are audited; customer history matches their orders.

**Status: ✅ DONE 2026-12-15** — cash sessions/movements/Z-report, refunds as
negative payments, customers + loyalty ledger, delivery zones/drivers/lifecycle,
employees/shifts/attendance; 6 new tests (39 total at that point).

### Milestone 5 — Reports & BI

Scope: sales by period/product/category/waiter, payment-method breakdown, tax report,
inventory valuation/consumption, export (CSV/PDF), dashboard charts. All figures
reconciled against orders/payments.

Definition of done: report totals reconcile exactly with raw order/payment data on a
seeded dataset (tested); exports open correctly; heavy queries are indexed/paginated.

**Status: ✅ DONE 2026-12-15** (charts + scheduled e-mail completed in M8 session) — sales/tax/
inventory reports + CSV/PDF export; 41 pytest passed, 89% coverage, build passed
(165 modules). Next: Milestone 6 (backup, notifications, real-time).

### Milestone 6 — Backup, notifications, real-time

Scope: scheduled + manual backup/restore (database + config), notifications
(kitchen ready, low stock, reservation reminders), WebSockets for live kitchen/POS
updates with polling fallback.

Definition of done: a backup taken on one machine restores on a clean install and the
app starts on the restored data (drill performed and documented); kitchen screen updates
without manual refresh; WebSocket disconnect degrades gracefully.

**Status: ✅ DONE 2026-12-15** — verified backups (manual/scheduled/import,
optional encryption), restore with safeguard + rollback, role-targeted
notifications (ready/low-stock/reservation/backup), WebSockets with
resume + polling fallback; 54 pytest passed (87%), 10 Vitest, build
passed (168 modules), Alembic `0006_backup_notifications_realtime`.
Restore drill documented in `docs/backup-restore.md` and automated in
tests. PostgreSQL backup path implemented but not executed here.

### Milestone 7 — PostgreSQL, Docker, offline

Scope: PostgreSQL as the production database (migrations, e.g. Alembic), full
`docker-compose` (backend + PostgreSQL), offline mode for POS (local queue, conflict
rules, sync status UI), data migration SQLite → PostgreSQL.

Definition of done: fresh `docker compose up` yields a working system; migrated data
passes reconciliation checks; POS keeps taking orders with the API unreachable and syncs
without duplicates or lost payments when it returns (tested scenario).

**Status: ◐ PARTIAL 2026-12-15** — backend Dockerfile + full compose
written (not executed: no Docker here), `scripts/migrate_db.py` with
reconciliation tested SQLite→SQLite, offline design documented
(`docs/offline-sync-design.md`). Offline POS queue implemented in M8 session (localStorage,
idempotency keys, conflict UI; discount/payment blocked offline).
Remaining: run compose + real PostgreSQL migration/backup
validation, offline disconnect drill on real terminals.

### Milestone 8 — Windows installer & hardening

Scope: Electron packaging (Windows installer, auto-update strategy), printer hardware
(thermal receipt + kitchen printer, ESC/POS), first-run setup wizard, production
hardening (secret management, log rotation, error reporting), user training docs.

Definition of done: installer installs on a clean Windows machine and reaches a working
login without developer tools; a real receipt prints on the target printer; uninstall/
upgrade preserves data.

**Status: ◐ PARTIAL 2026-12-15** — hardware adapters + simulated
printer/drawer/barcode, ESC/POS network printing, first-run setup
wizard, dashboard charts, scheduled report e-mail adapter, offline
POS queue, Electron config verification (19/19 static checks);
68 pytest passed (88%), 23 Vitest, build passed (171 modules).
Remaining: Windows installer build/test + signing/auto-update
decision, real hardware test, production hardening.

Later candidates (not committed): multi-branch, online ordering, accounting export,
mobile waiter app, QR-code menu/ordering.

## Highest risks

| Risk | Impact | Mitigation |
|---|---|---|
| **Offline sync conflicts** (two terminals edit the same order; payment taken offline) | Lost/duplicated money records — the worst failure for a POS | Design sync around append-only events + idempotency keys; payments are immutable once recorded; server is source of truth; explicit conflict UI, never silent overwrite. Dedicated milestone (7) with failure drills. |
| **Printing hardware** (thermal/ESC/POS variants, drivers, Arabic/French characters, cash drawer kick) | Receipts/kitchen tickets fail during service | Start with a printable HTML receipt (M1); isolate printing behind one module; test on the actual target printer early in M8, keep a PDF fallback. |
| **Electron packaging** (installer size, code signing, auto-update, antivirus false positives) | Staff cannot install/update; SmartScreen warnings erode trust | Package early in M8 on a clean Windows VM; decide signing before distribution; keep the web/LAN deployment as a fallback channel. |
| **PostgreSQL migration** (SQLite-isms, `Decimal`/timezone handling, concurrent writers) | Data corruption or a painful rewrite at production time | Portable SQLAlchemy models from M1; `Decimal`/`NUMERIC` and timezone-aware UTC timestamps from the start; migration + reconciliation tests in M7. |
| **Money rounding** (tax-inclusive prices, discounts, split bills, change) | Totals that don't reconcile; cash variance disputes | `Decimal` only, one rounding policy (documented in `docs/database.md`), server-side recomputation, property-style tests on totals. |
| **RBAC holes** (endpoint missing a role check; UI-only hiding) | Cashier voids payments, kitchen sees revenue, etc. | Default-deny: every endpoint declares roles explicitly; negative tests per role in pytest; audit log on sensitive actions. |
| Scope creep across modules 5–26 of the spec | Nothing finished, everything half-built | Milestone gates above; `TASKS.md` backlog stays backlog until its milestone starts. |

## Working rules

- French UI by default, MAD currency, dates/times in `Africa/Casablanca` for display,
  UTC in storage.
- No fake/demo data in production views: empty states are honest empty states.
- Every milestone updates `README.md` (status), `TASKS.md` (checklist) and
  `CHANGELOG.md` in the same change.
- Secrets only via `.env` (never committed); dev seed credentials are DEV ONLY.
