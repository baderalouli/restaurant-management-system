# Changelog

All notable changes to the Restaurant Management System are documented here.
Format follows [Keep a Changelog](https://keepachangelog.com/); versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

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
