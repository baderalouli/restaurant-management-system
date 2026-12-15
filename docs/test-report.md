# Test report — 2026-12-15 (Milestones 4 + 5, cumulative)

All numbers below are from commands actually run on 2026-12-15.

## Backend (pytest)

```
cd apps/backend && .venv/bin/python -m pytest ../../tests/backend -q --cov=app
→ 33 passed, 1 warning (Starlette deprecation), TOTAL coverage 91%
```

| Suite | Tests | Covers |
|---|---|---|
| `test_backend.py` (M1) | 12 | auth Argon2id, RBAC 401/403, products, order totals Decimal, transitions, payments, dashboard, audit |
| `test_tables_reservations.py` (M2) | 6 | tables, transfer/merge/split, reservation overlap/capacity/seat |
| `test_inventory.py` (M3) | 6 | ingredient CRUD+RBAC, movements, negative-stock prevention + override, recipe cost/margin, atomic deduction, insufficient-stock block, supplier/purchase partial receipt + weighted cost |
| `test_qr_ordering.py` (M3.5) | 9 | token lifecycle (regenerate/deactivate), RBAC, public menu, invalid/tampered/expired tokens, manipulated price ignored, idempotent duplicate, validation failures (empty/unknown/unavailable/qty), no-confirmation flow, takeaway setting, tracking security, DB-level idempotency uniqueness (concurrency guard), API-level E2E |

Critical-module coverage: `services/orders.py` 98%, `services/qr.py` 93%,
`services/inventory.py` 94%, `api/routes/qr.py` 85%, `api/routes/orders.py`
99%, `api/routes/inventory.py` 72% (lowest; mainly untested error branches of
supplier/purchase CRUD), overall **91%**.

## Frontend (Vitest + build)

```
cd apps/desktop && npm test        → 5 passed (src/lib/__tests__/qrCart.test.ts)
cd apps/desktop && npm run build   → passed (160 modules, tsc + vite)
```

Vitest covers the pure QR cart logic: add/increment, quantity cap 50,
per-item notes (300-char truncation), payload never contains prices,
idempotency keys distinct. No DOM/component tests yet (no Testing Library
setup); component behaviour is covered indirectly by the API E2E + build.

## E2E

API-level E2E (`test_qr_e2e_full_workflow_with_stock_deduction`): QR menu →
public order → staff confirmation → kitchen PREPARING/READY (kitchen role) →
SERVED → cash payment → COMPLETED → recipe deduction verified
(2 tajines = 0.525 kg poulet) → public tracking shows COMPLETED.
**Playwright/browser E2E was not run** — no browser harness in this
environment; this is stated honestly rather than simulated.

## Migrations / seed

- `alembic upgrade head` on fresh SQLite → `0003_inventory_recipes_suppliers`,
  then `0004_qr_ordering` (head), all new tables/columns present.
- `python -m app.seed` run twice: idempotent (6 users, 10 ingredients,
  13 recipe items, 10 movements, 1 supplier).

## Bugs found and fixed during this work

1. **RBAC leak in seed**: adding M3 permissions with a text replace also
   appended inventory/supplier permissions to CASHIER and WAITER roles.
   Caught by the new RBAC negative tests (cashier could create suppliers),
   fixed, re-verified 24/24 at that point.
2. **Layout unread-badge** JSX insertion missed its anchor, leaving an unused
   variable — caught by `tsc` in `npm run build`, fixed.
3. POS free-text table number replaced by real table selection (M2 gap).

## Milestones 4 + 5 run (2026-12-15)

```
cd apps/backend && .venv/bin/python -m pytest ../../tests/backend -q --cov=app
→ 41 passed, 1 warning (Starlette deprecation), TOTAL coverage 89%
cd apps/desktop && npm test → 5 passed; npm run build → passed (165 modules)
```

| Suite | Tests | Covers |
|---|---|---|
| `test_m4_operations.py` | 6 | cash session lifecycle/variance −5.00/Z-report/double-close 409, refund negative payment + REFUNDED + RBAC, customers CRUD/unique phone/loyalty earn 11 pts + redeem + history, delivery zone fee in total 125.00/lifecycle/driver scope, min-order 422, employees/account creation/role audit/shift overlap/attendance |
| `test_m5_reports.py` | 2 | sales reconciliation (Δrevenue +220.00, Δtax +20.00, cancelled excluded), CSV/PDF real content, tax by rate, inventory valuation sums |

New-module coverage: `api/routes/reports.py` 100%, `services/operations.py`
92%, `api/routes/payments.py` 100%. Overall 89% (down from 91%: larger
operations route surface, mainly untested error branches).
Migrations: alembic head `0005_cash_customers_delivery_employees` on fresh
SQLite; seed twice idempotent (7 users, 7 employees, 2 zones, demo customer).
Live smoke: uvicorn + login + `/api/health`, cash current, customers,
reports/sales all OK. Playwright still not run (no browser harness).

## Milestone 6 + 7-partial run (2026-12-15)

```
cd apps/backend && SCHEDULER_ENABLED=false .venv/bin/python -m pytest ../../tests/backend -q --cov=app
→ 54 passed, 1 warning (Starlette deprecation), TOTAL coverage 87%
cd apps/desktop && npm test → 10 passed; npm run build → passed (168 modules)
```

| Suite | Tests | Covers |
|---|---|---|
| `test_m6_backup_notifications_realtime.py` | 12 | ORDER_READY targeting/per-user read/preferences, low-stock crossing + scan dedupe, reservation reminder dedupe, backup create/verify/download/RBAC/settings, retention, corrupt archive → FAILED + restore blocked, encrypted backup roundtrip + missing-key failure, import verify/register + RBAC + corrupt rejection, scheduler tick due/not-due, WebSocket auth/resume/live push/bad token, restore confirmation+permission+safeguard+data-back+audit/notification |
| `test_m7_migration.py` | 1 | `scripts/migrate_db.py` SQLite→SQLite copy + reconciliation, non-empty target refusal, `--force` re-copy |

New-module coverage: `services/notifications.py` 94%,
`api/routes/notifications.py` 90%, `services/realtime.py` 87%,
`api/routes/backups.py` 83%, `api/routes/realtime.py` 82%,
`services/backup.py` 74% (PostgreSQL branches + rollback paths untested
here), `services/scheduler.py` 54% (async loop untested; tick function
tested). Overall 87%.

Migrations: alembic head `0006_backup_notifications_realtime` on fresh
SQLite (new tables + notification columns present). Seed run twice
idempotent. Live smoke: uvicorn + health 0.7.0 + backup create
(SUCCESS, verified) + notifications list OK.

Bugs found and fixed during this work:
1. WebSocket `Connection` dataclass was unhashable in the hub set
   (`eq=False` fix) — caught by the WS test.
2. Appending bytes to a zip did not fail verification (zip readers ignore
   trailing garbage) — verify/restore now also compare the archive
   SHA-256 against the checksum recorded at creation.
3. Restore hit `DetachedInstanceError` after closing the session —
   plain values are captured before the DB swap.
4. Full-suite order: the M1 lockout test locks the seeded waiter, so M6
   tests create fresh users via the employees API.

Not executed here (honest limits): Docker compose build/run, PostgreSQL
backup/restore and SQLite→PostgreSQL migration against a real
PostgreSQL, Playwright browser E2E. No Docker/PostgreSQL/browser harness
in this environment.
