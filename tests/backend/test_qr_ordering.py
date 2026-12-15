"""QR ordering: tokens, public menu/order, security, idempotency, E2E."""
import uuid
from decimal import Decimal
from conftest import login


def _key():
    return f"test-{uuid.uuid4()}"


def _table(client, admin, name="T1"):
    r = client.get("/api/tables", headers=admin)
    assert r.status_code == 200
    return next(t for t in r.json() if t["name"] == name)


def _product(client, admin, name="Harira"):
    r = client.get("/api/products", headers=admin)
    return next(p for p in r.json() if p["name"] == name)


def _issue(client, admin, table_name="T1"):
    table = _table(client, admin, table_name)
    r = client.post(f"/api/qr/tables/{table['id']}/regenerate",
                    headers=admin, json={})
    assert r.status_code == 200, r.text
    return table, r.json()["token"]


def _set_settings(client, admin, **kw):
    r = client.put("/api/qr/settings", headers=admin, json=kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_qr_admin_rbac_and_token_lifecycle(client, admin, cashier):
    table, token = _issue(client, admin)
    assert token.startswith("qr_") and "." in token
    # token carries no table/customer data
    assert table["name"] not in token
    # cashier can view but not manage tokens/settings
    assert client.get("/api/qr/tables", headers=cashier).status_code == 200
    assert client.post(f"/api/qr/tables/{table['id']}/regenerate",
                       headers=cashier, json={}).status_code == 403
    assert client.put("/api/qr/settings", headers=cashier,
                      json={"qr_ordering_enabled": False}).status_code == 403
    assert client.get("/api/qr/tables").status_code == 401
    # list never exposes plaintext tokens
    listing = client.get("/api/qr/tables", headers=admin).json()
    assert token not in str(listing)
    entry = next(t for t in listing["tables"] if t["table_id"] == table["id"])
    assert entry["has_token"] is True and entry["is_active"] is True
    # regenerate invalidates the old token
    _, new_token = _issue(client, admin)
    assert client.get("/api/public/menu", params={"token": token}).status_code == 404
    assert client.get("/api/public/menu", params={"token": new_token}).status_code == 200
    # deactivate rejects the current token
    r = client.post(f"/api/qr/tables/{table['id']}/deactivate", headers=admin)
    assert r.json()["deactivated"] == 1
    assert client.get("/api/public/menu", params={"token": new_token}).status_code == 404


def test_public_menu_and_invalid_tokens(client, admin):
    _set_settings(client, admin, qr_ordering_enabled=True,
                  qr_requires_staff_confirmation=True, qr_takeaway_enabled=False)
    _, token = _issue(client, admin, "T2")
    r = client.get("/api/public/menu", params={"token": token})
    assert r.status_code == 200, r.text
    menu = r.json()
    assert menu["table_name"] == "T2" and menu["kind"] == "TABLE"
    names = [p["name"] for c in menu["categories"] for p in c["products"]]
    assert "Harira" in names
    # garbage / tampered signature / empty tokens rejected
    for bad in ["", "hello", "qr_abc.def", token[:-2] + "xx", token.split(".")[0]]:
        assert client.get("/api/public/menu",
                          params={"token": bad}).status_code == 404, bad
    # ordering disabled globally
    _set_settings(client, admin, qr_ordering_enabled=False)
    assert client.get("/api/public/menu", params={"token": token}).status_code == 403
    _set_settings(client, admin, qr_ordering_enabled=True)


def test_public_order_flow_confirmation_and_tracking(client, admin):
    _set_settings(client, admin, qr_ordering_enabled=True,
                  qr_requires_staff_confirmation=True)
    table, token = _issue(client, admin, "T3")
    harira = _product(client, admin, "Harira")  # 25 MAD, tax 10%
    key = _key()
    payload = {"token": token, "idempotency_key": key, "customer_name": "Client QR",
               "items": [{"product_id": harira["id"], "quantity": 2,
                          "note": "Sans coriandre", "price": "0.01"}]}  # manipulated price
    r = client.post("/api/public/orders", json=payload)
    assert r.status_code == 201, r.text
    body = r.json()
    # server price wins: 2*25=50 + 10% tax = 55.00, status DRAFT awaiting staff
    assert body["total"] == "55.00" and body["status"] == "DRAFT"
    assert body["table_name"] == "T3" and body["duplicate"] is False
    tracking = body["tracking_token"]
    # duplicate submission returns same order, no second order/notification
    r2 = client.post("/api/public/orders", json=payload)
    assert r2.status_code == 201 and r2.json()["duplicate"] is True
    assert r2.json()["order_number"] == body["order_number"]
    orders = client.get("/api/orders", headers=admin).json()
    mine = [o for o in orders if o["order_number"] == body["order_number"]]
    assert len(mine) == 1 and mine[0]["source"] == "QR"
    assert mine[0]["table_id"] == table["id"]
    # staff notification exists exactly once for this order
    notifs = client.get("/api/notifications", headers=admin).json()
    mine_n = [n for n in notifs["items"] if n["order_id"] == mine[0]["id"]]
    assert len(mine_n) == 1 and mine_n[0]["type"] == "QR_ORDER"
    # tracking works with secret token, fails with order number / garbage
    st = client.get(f"/api/public/orders/{tracking}")
    assert st.status_code == 200 and st.json()["status"] == "DRAFT"
    assert client.get(f"/api/public/orders/{body['order_number']}").status_code == 404
    assert client.get("/api/public/orders/garbage").status_code == 404
    # staff confirms -> tracking reflects it
    oid = mine[0]["id"]
    for to in ["CONFIRMED", "SENT_TO_KITCHEN"]:
        assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                           json={"to_status": to}).status_code == 200
    assert client.get(f"/api/public/orders/{tracking}").json()["status"] == "SENT_TO_KITCHEN"
    # mark notification read
    assert client.post(f"/api/notifications/{mine_n[0]['id']}/read",
                       headers=admin).status_code == 200


def test_public_order_validation_failures(client, admin):
    _, token = _issue(client, admin, "T4")
    harira = _product(client, admin, "Harira")
    base = {"token": token, "customer_name": "X"}
    cases = [
        {"items": []},                                            # empty
        {"items": [{"product_id": 999999, "quantity": 1}]},       # unknown product
        {"items": [{"product_id": harira["id"], "quantity": 0}]},
        {"items": [{"product_id": harira["id"], "quantity": -3}]},
        {"items": [{"product_id": harira["id"], "quantity": 999}]},  # over max
    ]
    for case in cases:
        r = client.post("/api/public/orders",
                        json={**base, "idempotency_key": _key(), **case})
        assert r.status_code == 422, (case, r.text)
    # unavailable product rejected
    r = client.put(f"/api/products/{harira['id']}", headers=admin,
                   json={"is_available": False})
    assert r.status_code == 200
    try:
        r = client.post("/api/public/orders", json={
            **base, "idempotency_key": _key(),
            "items": [{"product_id": harira["id"], "quantity": 1}]})
        assert r.status_code == 422
        # and it disappears from the public menu
        menu = client.get("/api/public/menu", params={"token": token}).json()
        names = [p["name"] for c in menu["categories"] for p in c["products"]]
        assert "Harira" not in names
    finally:
        client.put(f"/api/products/{harira['id']}", headers=admin,
                   json={"is_available": True})
    # invalid token cannot order
    r = client.post("/api/public/orders", json={
        "token": "qr_invalid.token", "idempotency_key": _key(),
        "items": [{"product_id": harira["id"], "quantity": 1}]})
    assert r.status_code == 404


def test_no_confirmation_goes_straight_to_kitchen(client, admin):
    _set_settings(client, admin, qr_requires_staff_confirmation=False)
    try:
        _, token = _issue(client, admin, "T5")
        the = _product(client, admin, "Thé à la Menthe")
        r = client.post("/api/public/orders", json={
            "token": token, "idempotency_key": _key(),
            "items": [{"product_id": the["id"], "quantity": 1}]})
        assert r.status_code == 201 and r.json()["status"] == "SENT_TO_KITCHEN"
    finally:
        _set_settings(client, admin, qr_requires_staff_confirmation=True)


def test_takeaway_qr_setting(client, admin):
    r = client.post("/api/qr/takeaway/regenerate", headers=admin, json={})
    assert r.status_code == 200, r.text
    token = r.json()["token"]
    the = _product(client, admin, "Thé à la Menthe")
    # disabled by default -> menu and order rejected
    _set_settings(client, admin, qr_takeaway_enabled=False)
    assert client.get("/api/public/menu", params={"token": token}).status_code == 403
    _set_settings(client, admin, qr_takeaway_enabled=True,
                  qr_requires_staff_confirmation=True)
    try:
        menu = client.get("/api/public/menu", params={"token": token})
        assert menu.status_code == 200 and menu.json()["kind"] == "TAKEAWAY"
        r = client.post("/api/public/orders", json={
            "token": token, "idempotency_key": _key(), "customer_name": "À emporter",
            "items": [{"product_id": the["id"], "quantity": 1}]})
        assert r.status_code == 201 and r.json()["order_type"] == "TAKEAWAY"
        assert r.json()["table_name"] is None
    finally:
        _set_settings(client, admin, qr_takeaway_enabled=False)


def test_expired_token_rejected(client, admin):
    # issue then force expiry in DB via a 1-day token is not expired; instead
    # verify signature/expiry logic directly at service level.
    from datetime import datetime, timezone, timedelta
    from app.database.session import SessionLocal
    from app.models import TableQrToken
    from app.services.qr import resolve_token
    table, token = _issue(client, admin, "T6")
    db = SessionLocal()
    try:
        assert resolve_token(db, token) is not None
        row = db.query(TableQrToken).filter_by(table_id=table["id"],
                                               is_active=True).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()
        assert resolve_token(db, token) is None
    finally:
        db.close()
    assert client.get("/api/public/menu", params={"token": token}).status_code == 404


def test_qr_e2e_full_workflow_with_stock_deduction(client, admin, kitchen):
    """API-level E2E: QR menu -> order -> staff confirm -> kitchen -> pay ->
    complete -> recipe stock deducted -> tracking shows COMPLETED."""
    _set_settings(client, admin, qr_ordering_enabled=True,
                  qr_requires_staff_confirmation=True)
    stock = login(client, "stock", "Stock123!")
    _, token = _issue(client, admin, "T1")
    menu = client.get("/api/public/menu", params={"token": token}).json()
    tajine = next(p for c in menu["categories"] for p in c["products"]
                  if p["name"] == "Tajine Poulet Citron")
    poulet_before = next(i for i in client.get(
        "/api/inventory/ingredients", headers=stock).json()
        if i["name"] == "Poulet")
    r = client.post("/api/public/orders", json={
        "token": token, "idempotency_key": _key(), "customer_name": "E2E",
        "items": [{"product_id": tajine["id"], "quantity": 2}]})
    assert r.status_code == 201, r.text
    tracking = r.json()["tracking_token"]
    orders = client.get("/api/orders", headers=admin).json()
    order = next(o for o in orders if o["order_number"] == r.json()["order_number"])
    oid = order["id"]
    # staff confirmation then kitchen flow (kitchen role for PREPARING/READY)
    assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                       json={"to_status": "CONFIRMED"}).status_code == 200
    assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                       json={"to_status": "SENT_TO_KITCHEN"}).status_code == 200
    assert client.post(f"/api/orders/{oid}/transition", headers=kitchen,
                       json={"to_status": "PREPARING"}).status_code == 200
    assert client.post(f"/api/orders/{oid}/transition", headers=kitchen,
                       json={"to_status": "READY"}).status_code == 200
    assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                       json={"to_status": "SERVED"}).status_code == 200
    total = client.get(f"/api/orders/{oid}", headers=admin).json()["total"]
    r = client.post(f"/api/orders/{oid}/payments", headers=admin,
                    json={"method": "CASH", "amount": total})
    assert r.status_code in (200, 201), r.text
    assert client.post(f"/api/orders/{oid}/transition", headers=admin,
                       json={"to_status": "COMPLETED"}).status_code == 200
    # recipe: 2 tajines * 0.25 kg poulet * 1.05 waste = 0.525 kg deducted
    poulet_after = next(i for i in client.get(
        "/api/inventory/ingredients", headers=stock).json()
        if i["name"] == "Poulet")
    deducted = Decimal(poulet_before["current_stock"]) - Decimal(poulet_after["current_stock"])
    assert deducted == Decimal("0.525")
    assert client.get(f"/api/public/orders/{tracking}").json()["status"] == "COMPLETED"


def test_idempotency_key_unique_at_db_level(client, admin):
    """Concurrent duplicate submissions cannot both insert: unique constraint."""
    import pytest
    from sqlalchemy.exc import IntegrityError
    from app.database.session import SessionLocal
    from app.models import Order
    from decimal import Decimal
    key = _key()
    db = SessionLocal()
    try:
        def make(number):
            return Order(order_number=number, order_type="TAKEAWAY", status="DRAFT",
                         subtotal=Decimal("0"), tax_total=Decimal("0"),
                         discount_total=Decimal("0"), total=Decimal("0"),
                         source="QR", idempotency_key=key)
        db.add(make(f"CMD-TEST-{key[-6:]}-A")); db.commit()
        db.add(make(f"CMD-TEST-{key[-6:]}-B"))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        assert db.query(Order).filter_by(idempotency_key=key).count() == 1
    finally:
        db.close()
