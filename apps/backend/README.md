# Backend — Restaurant Management System (Milestone 1)

FastAPI + SQLAlchemy 2.x + Pydantic v2 + SQLite (dev). Argon2id hashing (argon2-cffi).
Tokens: PyJWT HS256 signed JWT with `jti`; logout stores jti in `revoked_tokens` DB denylist.
Lockout: 5 failed logins -> locked 15 min, HTTP **423**.

## Run / seed / test
```bash
cd apps/backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python -m app.seed          # dev-only users, idempotent
.venv/bin/uvicorn app.main:app --reload --port 8000
cd ../../ && apps/backend/.venv/bin/python -m pytest tests/backend -q
```
Dev users: admin/Admin123! manager/Manager123! cashier/Cashier123! waiter/Waiter123! kitchen/Kitchen123!
**Change these before any real use.**

## Contract notes
- Money: Decimal server-side, serialized as **strings** (e.g. `"82.50"`) to preserve precision. Currency MAD.
- `tax_rate` is a percent: `10` = 10%. Product price is pre-tax. subtotal=sum(price*qty);
  tax_total=sum(line*tax_rate%); discount_total=(subtotal+tax_total)*discount_percent%;
  total=subtotal+tax_total-discount_total. Rounded HALF_UP to cents.
- Order items snapshot product name + unit price. Order number `CMD-YYYYMMDD-0001`.
- Payments allowed from CONFIRMED onward (not DRAFT/CANCELLED), partial/split supported,
  overpayment -> 422. Payment does **not** auto-change order status (SERVED->COMPLETED is explicit).
- Dashboard `today_revenue` = sum of payments created today (UTC). `low_stock_alerts` is `[]`
  (inventory is a later milestone — not faked).
- DB: `DATABASE_URL` env, default `sqlite:///./rms.db`. Startup runs `create_all` for milestone 1;
  Alembic scaffold present (`alembic.ini`, `alembic/env.py`, `alembic/versions/0001_initial.py`):
  `alembic upgrade head` creates the same initial schema. Future schema changes should be new migrations.
