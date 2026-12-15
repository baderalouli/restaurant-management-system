# Test report — 2026-12-15 (Milestones 3 + 3.5 QR)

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
