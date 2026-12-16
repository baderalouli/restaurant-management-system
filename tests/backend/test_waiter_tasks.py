"""Waiter task system: routing, isolation, claim/assign, confirm/serve,
manager overview, waiter-created orders, targeted notifications."""
import uuid
from datetime import datetime, timedelta, timezone

from conftest import login


def _key():
    return f"test-{uuid.uuid4()}"


def _unlock(username):
    """Seeded waiter is locked by the M1 lockout test in full-suite runs."""
    from app.database.session import SessionLocal
    from app.models import User
    db = SessionLocal()
    try:
        u = db.query(User).filter_by(username=username).first()
        assert u is not None, username
        u.failed_attempts = 0
        u.locked_until = None
        u.is_active = True
        db.commit()
        return u.id
    finally:
        db.close()


def _waiters(client):
    _unlock("waiter")
    _unlock("waiter2")
    a = login(client, "waiter", "Waiter123!")
    b = login(client, "waiter2", "Waiter123!")
    me_a = client.get("/api/auth/me", headers=a).json()
    me_b = client.get("/api/auth/me", headers=b).json()
    return a, me_a, b, me_b


def _tables(client, admin):
    r = client.get("/api/tables", headers=admin)
    assert r.status_code == 200
    return {t["name"]: t for t in r.json()}


def _product(client, admin, name="Harira"):
    return next(p for p in client.get("/api/products", headers=admin).json()
                if p["name"] == name)


def _assign_tables(client, manager, admin, waiter_id, waiter2_id):
    tables = _tables(client, admin)
    for name in ("T1", "T2", "T3"):
        r = client.post(f"/api/tasks/tables/{tables[name]['id']}/assign",
                        headers=manager, json={"waiter_id": waiter_id})
        assert r.status_code == 200, r.text
    for name in ("T4", "T5", "T6"):
        r = client.post(f"/api/tasks/tables/{tables[name]['id']}/assign",
                        headers=manager, json={"waiter_id": waiter2_id})
        assert r.status_code == 200, r.text
    return _tables(client, admin)


def _qr_order(client, admin, table_name):
    tables = _tables(client, admin)
    table = tables[table_name]
    r = client.post(f"/api/qr/tables/{table['id']}/regenerate",
                    headers=admin, json={})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    client.put("/api/qr/settings", headers=admin, json={
        "qr_ordering_enabled": True, "qr_requires_staff_confirmation": True})
    harira = _product(client, admin)
    r = client.post("/api/public/orders", json={
        "token": token, "idempotency_key": _key(),
        "customer_name": "Client QR tâches",
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201, r.text
    orders = client.get("/api/orders", headers=admin).json()
    return next(o for o in orders
                if o["order_number"] == r.json()["order_number"])


def _notifs(client, headers, order_id=None, type_=None):
    items = client.get("/api/notifications", headers=headers,
                       params={"limit": 200}).json()["items"]
    return [n for n in items
            if (order_id is None or n["order_id"] == order_id)
            and (type_ is None or n["type"] == type_)]


def _ids(rows):
    return [r["id"] for r in rows]


# ---------- seed / permissions ----------
def test_seed_waiters_tables_and_permissions(client, admin, manager, cashier):
    a, me_a, b, me_b = _waiters(client)
    assert me_a["username"] == "waiter" and me_b["username"] == "waiter2"
    for me in (me_a, me_b):
        assert "WAITER" in me["roles"]
        assert "tasks.view" in me["permissions"]
        assert "tasks.claim" in me["permissions"]
        assert "tasks.manage" not in me["permissions"]
    mgr = client.get("/api/auth/me", headers=manager).json()
    assert {"tasks.view", "tasks.claim", "tasks.manage"} <= set(mgr["permissions"])
    adm = client.get("/api/auth/me", headers=admin).json()
    assert {"tasks.view", "tasks.claim", "tasks.manage"} <= set(adm["permissions"])
    # Cashier has no task access.
    assert client.get("/api/tasks/me", headers=cashier).status_code == 403
    assert client.get("/api/tasks", headers=cashier).status_code == 403
    assert client.get("/api/tasks/me").status_code == 401
    # Seed assignment T1-T3 -> waiter, T4-T6 -> waiter2 (re-asserted via
    # the manager endpoint so the test is order-independent, then the
    # seeded state is what _assign_tables restores).
    tables = _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    for name in ("T1", "T2", "T3"):
        assert tables[name]["waiter_id"] == me_a["id"]
    for name in ("T4", "T5", "T6"):
        assert tables[name]["waiter_id"] == me_b["id"]


def test_my_tasks_shape_and_counts(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    mine = client.get("/api/tasks/me", headers=a)
    assert mine.status_code == 200, mine.text
    body = mine.json()
    assert body["waiter"] == {"id": me_a["id"], "username": "waiter",
                              "full_name": me_a["full_name"]}
    assert {"T1", "T2", "T3"} <= {t["name"] for t in body["tables"]}
    assert not ({"T4", "T5", "T6"} & {t["name"] for t in body["tables"]})
    t1 = next(t for t in body["tables"] if t["name"] == "T1")
    assert t1["area_name"] and t1["status"] and "active_order" in t1
    for key in ("qr_to_confirm", "ready_to_serve", "active_orders",
                "reservations_to_seat", "unassigned_pool"):
        assert isinstance(body[key], list)
        assert body["counts"][key] == len(body[key])
    assert body["counts"]["tables"] == len(body["tables"])
    # Every own order really belongs to waiter A.
    for key in ("qr_to_confirm", "ready_to_serve", "active_orders"):
        assert all(o["waiter_id"] == me_a["id"] for o in body[key])
    assert all(o["waiter_id"] is None for o in body["unassigned_pool"])


# ---------- QR routing + isolation + confirm/serve ----------
def test_qr_routing_isolation_confirm_and_serve(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    order = _qr_order(client, admin, "T1")  # T1 belongs to waiter A
    oid = order["id"]
    assert order["waiter_id"] == me_a["id"] and order["status"] == "DRAFT"

    # Targeted notification: A sees it, B does not, admin sees only the
    # role notification (targeted one is invisible even to SUPER_ADMIN).
    assert len(_notifs(client, a, oid, "QR_ORDER")) == 1
    assert _notifs(client, a, oid, "QR_ORDER")[0]["target_user_id"] == me_a["id"]
    assert _notifs(client, b, oid, "QR_ORDER") == []
    admin_notifs = _notifs(client, admin, oid, "QR_ORDER")
    assert len(admin_notifs) == 1
    assert admin_notifs[0]["target_user_id"] is None
    assert len(_notifs(client, manager, oid, "QR_ORDER")) == 1
    # B cannot mark A's targeted notification read.
    targeted_id = _notifs(client, a, oid, "QR_ORDER")[0]["id"]
    assert client.post(f"/api/notifications/{targeted_id}/read",
                       headers=b).status_code == 404

    # Task isolation in /me.
    mine_a = client.get("/api/tasks/me", headers=a).json()
    mine_b = client.get("/api/tasks/me", headers=b).json()
    assert oid in _ids(mine_a["qr_to_confirm"])
    assert oid in _ids(mine_a["active_orders"])
    assert oid not in _ids(mine_b["qr_to_confirm"])
    assert oid not in _ids(mine_b["active_orders"])
    assert oid not in _ids(mine_a["unassigned_pool"])
    entry = next(o for o in mine_a["qr_to_confirm"] if o["id"] == oid)
    assert entry["table_name"] == "T1"
    assert entry["waiter_username"] == "waiter"

    # B cannot confirm A's order; A confirms DRAFT -> SENT_TO_KITCHEN.
    assert client.post(f"/api/tasks/orders/{oid}/confirm-qr",
                       headers=b).status_code == 403
    r = client.post(f"/api/tasks/orders/{oid}/confirm-qr", headers=a)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "SENT_TO_KITCHEN"
    # Second confirm is a conflict.
    assert client.post(f"/api/tasks/orders/{oid}/confirm-qr",
                       headers=a).status_code == 409

    # Kitchen makes it READY: targeted ready notification to A only.
    for to in ("PREPARING", "READY"):
        assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                           json={"to_status": to}).status_code == 200
    ready_a = _notifs(client, a, oid, "ORDER_READY")
    assert len(ready_a) == 1 and ready_a[0]["target_user_id"] == me_a["id"]
    assert _notifs(client, b, oid, "ORDER_READY") == []
    assert len(_notifs(client, admin, oid, "ORDER_READY")) == 1  # role only

    mine_a = client.get("/api/tasks/me", headers=a).json()
    mine_b = client.get("/api/tasks/me", headers=b).json()
    assert oid in _ids(mine_a["ready_to_serve"])
    assert oid not in _ids(mine_b["ready_to_serve"])

    # B cannot serve A's order; A serves, then serving again conflicts.
    assert client.post(f"/api/tasks/orders/{oid}/serve",
                       headers=b).status_code == 403
    r = client.post(f"/api/tasks/orders/{oid}/serve", headers=a)
    assert r.status_code == 200 and r.json()["status"] == "SERVED"
    assert client.post(f"/api/tasks/orders/{oid}/serve",
                       headers=a).status_code == 409


# ---------- unassigned pool + claim ----------
def test_unassigned_pool_claim(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    # Takeaway QR order has no table/waiter -> pool.
    r = client.post("/api/qr/takeaway/regenerate", headers=admin, json={})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    client.put("/api/qr/settings", headers=admin, json={
        "qr_ordering_enabled": True, "qr_requires_staff_confirmation": True,
        "qr_takeaway_enabled": True})
    try:
        harira = _product(client, admin)
        r = client.post("/api/public/orders", json={
            "token": token, "idempotency_key": _key(),
            "items": [{"product_id": harira["id"], "quantity": 1}]})
        assert r.status_code == 201, r.text
        orders = client.get("/api/orders", headers=admin).json()
        order = next(o for o in orders
                     if o["order_number"] == r.json()["order_number"])
        oid = order["id"]
        assert order["waiter_id"] is None
        # Pool notification includes the WAITER role: both waiters see it.
        assert len(_notifs(client, a, oid, "QR_ORDER")) == 1
        assert len(_notifs(client, b, oid, "QR_ORDER")) == 1
        for headers in (a, b):
            mine = client.get("/api/tasks/me", headers=headers).json()
            assert oid in _ids(mine["unassigned_pool"])
        # Unassigned: a waiter must claim before confirming.
        assert client.post(f"/api/tasks/orders/{oid}/confirm-qr",
                           headers=b).status_code == 403
        # B claims; re-claim by B is idempotent, claim by A conflicts.
        r = client.post(f"/api/tasks/orders/{oid}/claim", headers=b)
        assert r.status_code == 200 and r.json()["waiter_id"] == me_b["id"]
        assert client.post(f"/api/tasks/orders/{oid}/claim",
                           headers=b).status_code == 200
        assert client.post(f"/api/tasks/orders/{oid}/claim",
                           headers=a).status_code == 409
        mine_a = client.get("/api/tasks/me", headers=a).json()
        mine_b = client.get("/api/tasks/me", headers=b).json()
        assert oid not in _ids(mine_a["unassigned_pool"])
        assert oid in _ids(mine_b["qr_to_confirm"])
        # Now B can confirm it.
        r = client.post(f"/api/tasks/orders/{oid}/confirm-qr", headers=b)
        assert r.status_code == 200 and r.json()["status"] == "SENT_TO_KITCHEN"
    finally:
        client.put("/api/qr/settings", headers=admin,
                   json={"qr_takeaway_enabled": False})


# ---------- manager overview / reassign / table assign ----------
def test_manager_overview_and_reassign(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    # Waiters cannot see the overview.
    assert client.get("/api/tasks", headers=a).status_code == 403
    overview = client.get("/api/tasks", headers=manager)
    assert overview.status_code == 200, overview.text
    body = overview.json()
    usernames = [w["waiter"]["username"] for w in body["waiters"]]
    assert "waiter" in usernames and "waiter2" in usernames
    assert isinstance(body["unassigned_pool"], list)
    assert body["counts"]["waiters"] == len(body["waiters"])
    assert body["counts"]["unassigned_pool"] == len(body["unassigned_pool"])

    order = _qr_order(client, admin, "T2")  # waiter A's table
    oid = order["id"]
    assert order["waiter_id"] == me_a["id"]
    # Waiter cannot reassign; manager can, B is notified (targeted).
    assert client.post(f"/api/tasks/orders/{oid}/assign", headers=a,
                       json={"waiter_id": me_b["id"]}).status_code == 403
    r = client.post(f"/api/tasks/orders/{oid}/assign", headers=manager,
                    json={"waiter_id": me_b["id"]})
    assert r.status_code == 200 and r.json()["waiter_id"] == me_b["id"]
    assigned = _notifs(client, b, oid, "TASK_ASSIGNED")
    assert len(assigned) == 1
    assert assigned[0]["target_user_id"] == me_b["id"]
    assert _notifs(client, a, oid, "TASK_ASSIGNED") == []
    mine_a = client.get("/api/tasks/me", headers=a).json()
    mine_b = client.get("/api/tasks/me", headers=b).json()
    assert oid not in _ids(mine_a["qr_to_confirm"])
    assert oid in _ids(mine_b["qr_to_confirm"])
    # Assigning to a non-WAITER user is 422.
    staff = client.get("/api/staff", headers=admin).json()
    cashier_id = next(u["id"] for u in staff if "CASHIER" in u["roles"])
    assert client.post(f"/api/tasks/orders/{oid}/assign", headers=manager,
                       json={"waiter_id": cashier_id}).status_code == 422
    assert client.post(f"/api/tasks/orders/{oid}/assign", headers=manager,
                       json={"waiter_id": 999999}).status_code == 422
    # Overview reflects the reassignment.
    body = client.get("/api/tasks", headers=manager).json()
    bundle_b = next(w for w in body["waiters"]
                    if w["waiter"]["username"] == "waiter2")
    assert oid in _ids(bundle_b["qr_to_confirm"])


def test_manager_table_assign_updates_active_orders(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    tables = _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    harira = _product(client, admin)
    # POS order by admin on T2 inherits waiter A.
    r = client.post("/api/orders", headers=admin, json={
        "order_type": "DINE_IN", "table_id": tables["T2"]["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    assert r.json()["waiter_id"] == me_a["id"]
    # Waiter cannot assign tables.
    assert client.post(f"/api/tasks/tables/{tables['T2']['id']}/assign",
                       headers=a,
                       json={"waiter_id": me_b["id"]}).status_code == 403
    # Manager moves T2 to B: active order follows, B notified.
    r = client.post(f"/api/tasks/tables/{tables['T2']['id']}/assign",
                    headers=manager, json={"waiter_id": me_b["id"]})
    assert r.status_code == 200, r.text
    assert r.json()["waiter_id"] == me_b["id"]
    assert oid in r.json()["updated_order_ids"]
    order = client.get(f"/api/orders/{oid}", headers=admin).json()
    assert order["waiter_id"] == me_b["id"]
    table_notifs = [n for n in _notifs(client, b, type_="TASK_ASSIGNED")
                    if n["entity_type"] == "restaurant_table"
                    and n["entity_id"] == tables["T2"]["id"]]
    assert table_notifs and table_notifs[-1]["target_user_id"] == me_b["id"]
    # Restore T2 to A (order follows back); unassign validation.
    r = client.post(f"/api/tasks/tables/{tables['T2']['id']}/assign",
                    headers=manager, json={"waiter_id": me_a["id"]})
    assert r.status_code == 200
    assert client.get(f"/api/orders/{oid}",
                      headers=admin).json()["waiter_id"] == me_a["id"]
    staff = client.get("/api/staff", headers=admin).json()
    cashier_id = next(u["id"] for u in staff if "CASHIER" in u["roles"])
    assert client.post(f"/api/tasks/tables/{tables['T2']['id']}/assign",
                       headers=manager,
                       json={"waiter_id": cashier_id}).status_code == 422


# ---------- waiter-created POS orders ----------
def test_waiter_created_pos_order_belongs_to_waiter(client, admin, manager,
                                                    cashier):
    a, me_a, b, me_b = _waiters(client)
    tables = _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    harira = _product(client, admin)
    # A creates on B's table T4 without waiter_id -> waiter is A (self
    # wins over the table waiter).
    r = client.post("/api/orders", headers=a, json={
        "order_type": "DINE_IN", "table_id": tables["T4"]["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201, r.text
    assert r.json()["waiter_id"] == me_a["id"]
    # A cannot assign to B; A assigning to self is fine.
    assert client.post("/api/orders", headers=a, json={
        "order_type": "TAKEAWAY", "waiter_id": me_b["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]}
    ).status_code == 403
    r = client.post("/api/orders", headers=a, json={
        "order_type": "TAKEAWAY", "waiter_id": me_a["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201 and r.json()["waiter_id"] == me_a["id"]
    # Manager (tasks.manage) may assign to any waiter.
    r = client.post("/api/orders", headers=manager, json={
        "order_type": "TAKEAWAY", "waiter_id": me_b["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201 and r.json()["waiter_id"] == me_b["id"]
    # Non-waiter (cashier) on T1 still inherits the table waiter.
    r = client.post("/api/orders", headers=cashier, json={
        "order_type": "DINE_IN", "table_id": tables["T1"]["id"],
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 201 and r.json()["waiter_id"] == me_a["id"]


# ---------- reservations ----------
def test_reservation_to_seat_and_seating_isolation(client, admin, manager):
    a, me_a, b, me_b = _waiters(client)
    _assign_tables(client, manager, admin, me_a["id"], me_b["id"])
    # Fresh table assigned to A so no active order blocks seating.
    areas = client.get("/api/areas", headers=admin).json()
    r = client.post("/api/tables", headers=admin, json={
        "area_id": areas[0]["id"], "name": f"WT-{uuid.uuid4().hex[:6]}",
        "capacity": 4})
    assert r.status_code == 201, r.text
    table = r.json()
    r = client.post(f"/api/tasks/tables/{table['id']}/assign",
                    headers=manager, json={"waiter_id": me_a["id"]})
    assert r.status_code == 200, r.text
    # Midday today (UTC) so "reservations today" holds at any run time.
    noon = datetime.now(timezone.utc).replace(hour=12, minute=0, second=0,
                                              microsecond=0)
    r = client.post("/api/reservations", headers=admin, json={
        "customer_name": "Client Tâches", "party_size": 2,
        "table_id": table["id"],
        "starts_at": noon.isoformat(),
        "ends_at": (noon + timedelta(hours=1)).isoformat()})
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    assert r.json()["status"] == "PENDING"
    mine_a = client.get("/api/tasks/me", headers=a).json()
    mine_b = client.get("/api/tasks/me", headers=b).json()
    assert rid in _ids(mine_a["reservations_to_seat"])
    assert rid not in _ids(mine_b["reservations_to_seat"])
    # B cannot seat A's reservation; A seats it (PENDING -> SEATED).
    assert client.post(f"/api/tasks/reservations/{rid}/seat",
                       headers=b).status_code == 403
    r = client.post(f"/api/tasks/reservations/{rid}/seat", headers=a)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "SEATED"
    assert body["order"]["status"] == "DRAFT"
    assert body["order"]["waiter_id"] == me_a["id"]
    assert body["order"]["table_id"] == table["id"]
    # Seating again conflicts.
    assert client.post(f"/api/tasks/reservations/{rid}/seat",
                       headers=a).status_code == 409


# ---------- migration 0009 ----------
def test_migration_0009_upgrade_downgrade(tmp_path, monkeypatch):
    """Fresh DB to 0008, pre-existing roles, upgrade to head seeds the
    tasks permissions; downgrade removes columns + permissions."""
    from pathlib import Path

    import sqlalchemy as sa
    from alembic import command
    from alembic.config import Config

    backend = Path(__file__).resolve().parents[2] / "apps" / "backend"
    db_path = tmp_path / "mig.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    cfg = Config(str(backend / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend / "alembic"))

    command.upgrade(cfg, "0008_product_image_url")
    engine = sa.create_engine(f"sqlite:///{db_path}")
    with engine.begin() as conn:
        for role in ("WAITER", "MANAGER", "OWNER", "SUPER_ADMIN", "CASHIER"):
            conn.execute(sa.text("INSERT INTO roles (name) VALUES (:n)"),
                         {"n": role})
    command.upgrade(cfg, "head")
    insp = sa.inspect(engine)
    for table in ("staff_notifications", "realtime_events"):
        cols = {c["name"] for c in insp.get_columns(table)}
        assert "target_user_id" in cols
    with engine.connect() as conn:
        links = {(r[0], r[1]) for r in conn.execute(sa.text(
            "SELECT roles.name, permissions.name FROM role_permissions "
            "JOIN roles ON roles.id = role_permissions.role_id "
            "JOIN permissions ON permissions.id = "
            "role_permissions.permission_id"))}
    assert ("WAITER", "tasks.view") in links
    assert ("WAITER", "tasks.claim") in links
    assert ("WAITER", "tasks.manage") not in links
    for role in ("MANAGER", "OWNER", "SUPER_ADMIN"):
        assert (role, "tasks.manage") in links
    assert not any(role == "CASHIER" for role, _ in links)
    # Upgrade is idempotent at head; downgrade cleans up.
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "0008_product_image_url")
    insp = sa.inspect(engine)
    for table in ("staff_notifications", "realtime_events"):
        cols = {c["name"] for c in insp.get_columns(table)}
        assert "target_user_id" not in cols
    with engine.connect() as conn:
        names = {r[0] for r in conn.execute(sa.text(
            "SELECT name FROM permissions WHERE name LIKE 'tasks.%'"))}
    assert names == set()
    command.upgrade(cfg, "head")  # re-upgrade after downgrade works
    engine.dispose()


def test_setup_wizard_creates_tasks_permissions():
    """Setup wizard derives RBAC from seed ALL/ROLE_PERMS, so a fresh
    install gets the tasks permissions with the same role mapping."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app.database.base import Base
    import app.models  # noqa: F401  (register tables)
    from app.models import Role
    from app.services.setup import initialize_system

    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        admin, _ = initialize_system(
            db, {"name": "Resto Test"},
            {"username": "boss", "password": "Boss12345",
             "full_name": "Boss"})
        db.commit()
        assert {"tasks.view", "tasks.claim", "tasks.manage"} <= \
            set(admin.permission_names)
        waiter_role = db.query(Role).filter_by(name="WAITER").first()
        waiter_perms = {p.name for p in waiter_role.permissions}
        assert {"tasks.view", "tasks.claim"} <= waiter_perms
        assert "tasks.manage" not in waiter_perms
        manager_role = db.query(Role).filter_by(name="MANAGER").first()
        assert "tasks.manage" in {p.name for p in manager_role.permissions}
    finally:
        db.close()
        engine.dispose()
