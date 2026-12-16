# Restaurant Management System (RMS)

Desktop restaurant management system for a single restaurant / small chain in Morocco.
Default language: **French**. Default currency: **MAD (dirham marocain)**.
Designed for non-technical staff: fast POS, clear kitchen flow, reliable totals, audit trail.

> **Status: Milestone 8 partial — hardware/setup/charts/offline done (verified 2026-12-15).** Everything in M1–M6 plus: printer/cash-drawer/barcode adapters with simulated mode + ESC/POS network printing, first-run setup wizard, dashboard charts, scheduled report e-mail adapter (simulated outbox by default), offline POS order queue with idempotency + conflict UI, Electron packaging config verification. 68 backend tests (88% coverage), 23 frontend tests — see `docs/test-report.md`, `docs/hardware.md`, `docs/backup-restore.md`. Windows installer and real-printer test are **not** done yet.
> Items marked *not yet* are planned for later milestones and must not be assumed to work.
> Verification status (tests / frontend build) is updated by the maintainer after each run;
> see `TASKS.md` and `CHANGELOG.md` for the honest checklist.

## Stack

| Layer | Technology |
|---|---|
| Desktop / frontend | Electron + React + TypeScript + Vite + Tailwind CSS |
| Backend API | FastAPI (Python) + SQLAlchemy |
| Database (dev) | SQLite |
| Database (production target) | PostgreSQL 16 (see `docker-compose.yml`, `docs/database.md`) |
| Auth | Argon2id password hashing, JWT sessions, RBAC enforced on the backend |
| Money | `Decimal` everywhere — never binary floats for totals |
| Tests | pytest (backend), frontend production build (`npm run build`) |
| Packaging (later) | Docker for backend/PostgreSQL, Windows installer for Electron |

## Milestone 1 — what it covers

**In scope (Milestone 1):**

- Project skeleton: `apps/backend` (FastAPI) + `apps/desktop` (Electron/React).
- Authentication with Argon2id + role-based access control (RBAC), 8 roles:
  `SUPER_ADMIN`, `OWNER`, `MANAGER`, `CASHIER`, `WAITER`, `KITCHEN`,
  `INVENTORY_MANAGER`, `DELIVERY_DRIVER`.
- Core workflow: **Products → Orders → Kitchen → Payment → Receipt**.
- Order state machine:
  `DRAFT → CONFIRMED → SENT_TO_KITCHEN → PREPARING → READY → SERVED → COMPLETED`,
  plus `CANCELLED` (see `docs/architecture.md`).
- Order totals computed server-side with `Decimal` (subtotal, tax, discount, total).
- SQLite for development; seed data kept separate from migrations/schema code.
- Basic dashboard fed by real API data (no hard-coded demo figures in production views).
- Audit log for sensitive actions (login, order transitions, payments, cancellations).
- Backend tests with pytest; frontend build verified.

**Not yet (later milestones):**

- PostgreSQL in production, full Docker deployment (written, not executed here).
- Windows installer (`.exe`) build/test, code signing, auto-update.
- Real printer/drawer test on target hardware (simulation + ESC/POS code done).

See `DEVELOPMENT_PLAN.md` for the milestone roadmap and `TASKS.md` for the checklist.

## Quickstart (development)

Prerequisites: Python 3.11+, Node.js 20+, npm.

### Backend

```bash
cd apps/backend
python -m venv .venv
# Windows (CMD):  .venv\Scripts\activate
# Linux/macOS:    source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed          # creates dev users + sample products (DEV ONLY)
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000   # 0.0.0.0 = reachable from phones on the LAN (QR menu)
```

API base URL: `http://localhost:8000` — interactive docs at `http://localhost:8000/docs`
(if enabled in the backend configuration).

### Frontend / desktop

```bash
cd apps/desktop
npm install
npm run dev
```

The frontend reads the API URL from `VITE_API_URL` (see `.env.example`); when
unset it uses the same origin and Vite proxies `/api` + `/ws` to the backend,
so localhost, the PC's LAN IP and the public tunnel URL all work through a
single origin.

**QR codes on phones (same Wi-Fi):** a QR generated while the admin page is
open on `127.0.0.1`/`localhost` embeds that loopback address and will not open
on a customer's phone. In *QR codes → Réglages*, set **URL publique de base**
to the PC's LAN address, e.g. `http://192.168.1.5:5173` (find it with
`ipconfig` on Windows), save, then regenerate the table QR. Backend must bind
`0.0.0.0:8000` and Vite already listens on all interfaces (`host: true`).
The phone must be on the same Wi-Fi; allow ports 5173/8000 in the Windows
firewall if prompted. Note the LAN IP can change (DHCP) — a DHCP reservation
on the router keeps printed QR codes valid.

**QR codes from anywhere (mobile data, no same Wi-Fi):** run
`scripts\start-rms.ps1 -Tunnel` (or the desktop shortcut). It starts a free
Cloudflare quick tunnel (no account), points `qr_public_base_url` at the
tunnel URL automatically, and clients scan over any internet connection.
Quick-tunnel URLs change on every restart, so regenerate the table QR codes
after each restart. Anyone with the URL can reach the staff login page: use
a strong admin password. For a permanent URL, use a named Cloudflare tunnel
with your own domain (free Cloudflare account).

### Tests

```bash
cd apps/backend
pytest
```

Frontend build check:

```bash
cd apps/desktop
npm run build
```

### PostgreSQL (optional, later milestone)

`docker-compose.yml` currently provides **PostgreSQL 16 only**. The backend service is
added in the Docker/PostgreSQL milestone once a backend `Dockerfile` exists:

```bash
docker compose up -d postgres
```

## Dev seed accounts — DEV ONLY

Created by `python -m app.seed` for local development only.
**Never use these in production. Change/remove them before any real deployment.**

| Role | Username (dev) | Password (dev) |
|---|---|---|
| `SUPER_ADMIN` | `admin` | `Admin123!` |
| `MANAGER` | `manager` | `Manager123!` |
| `CASHIER` | `cashier` | `Cashier123!` |
| `WAITER` | `waiter` | `Waiter123!` |
| `KITCHEN` | `kitchen` | `Kitchen123!` |
| `INVENTORY_MANAGER` | `stock` | `Stock123!` |
| `DELIVERY_DRIVER` | `driver` | `Driver123!` |

The seed creates all 8 roles with their permissions and dev logins for 7 of them;
only `OWNER` has no seeded login. The seed script (`apps/backend/app/seed.py`) is the source of truth — if it
changes, this table must be updated in the same commit.

## Project structure

```text
restaurant-management-system/
├── README.md
├── DEVELOPMENT_PLAN.md
├── TASKS.md
├── CHANGELOG.md
├── .env.example
├── .gitignore
├── docker-compose.yml        # PostgreSQL 16 only for now
├── docs/
│   ├── architecture.md
│   ├── database.md
│   └── user-guide.md         # guide utilisateur (français)
└── apps/
    ├── backend/              # FastAPI + SQLAlchemy (see apps/backend)
    │   ├── app/
    │   │   ├── main.py
    │   │   ├── seed.py       # dev seed, separated from schema/migrations
    │   │   └── ...           # auth, products, orders, payments, audit, dashboard
    │   ├── tests/            # pytest
    │   └── requirements.txt
    └── desktop/              # Electron + React + TypeScript + Vite + Tailwind
        ├── src/
        └── package.json
```

## Documentation

- `DEVELOPMENT_PLAN.md` — milestones, architecture decisions, risks, definition of done.
- `TASKS.md` — checklist per milestone/module.
- `docs/architecture.md` — modules, API contract, order state machine, security.
- `docs/database.md` — data model, money handling, seed separation, PostgreSQL path.
- `docs/user-guide.md` — guide utilisateur en français.
- `docs/backup-restore.md` — sauvegarde/restauration + exercice de restauration.
- `CHANGELOG.md` — version history.

## Security notes

- Passwords are hashed with **Argon2id**; plain-text passwords are never stored or logged.
- RBAC is enforced **on the backend** for every endpoint; hiding a button in the UI is
  never the security control.
- Electron runs with `contextIsolation` enabled and Node integration disabled in the
  renderer (see `docs/architecture.md`).
- Copy `.env.example` to `.env` and set a real `SECRET_KEY` (JWT signing secret)
  before any non-local use.
  Never commit `.env`.
