# Changelog

All notable changes to the Restaurant Management System are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
