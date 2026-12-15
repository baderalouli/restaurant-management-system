"""Milestone 4: cash sessions, refunds, customers/loyalty, delivery, employees."""
from decimal import Decimal
from conftest import login


def _product(client, admin, name, price="100.00"):
    cats = client.get("/api/categories", headers=admin).json()
    return client.post("/api/products", headers=admin,
                       json={"name": name, "category_id": cats[1]["id"],
                             "price": price, "tax_rate": "10"}).json()


def _order(client, headers, product_id, qty=1, **kw):
    body = {"order_type": "TAKEAWAY",
            "items": [{"product_id": product_id, "quantity": qty}]}
    body.update(kw)
    r = client.post("/api/orders", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_cash_session_lifecycle_variance_and_zreport(client, admin, cashier, kitchen):
    # kitchen has no cash permission
    assert client.get("/api/cash/sessions", headers=kitchen).status_code == 403
    # ensure clean slate
    cur = client.get("/api/cash/sessions/current", headers=cashier).json()
    if cur:
        client.post(f"/api/cash/sessions/{cur['id']}/close", headers=cashier,
                    json={"counted_cash": cur["expected_cash"]})
    r = client.post("/api/cash/sessions", headers=cashier,
                    json={"opening_float": "200.00"})
    assert r.status_code == 201, r.text
    sid = r.json()["id"]
    # second open rejected
    assert client.post("/api/cash/sessions", headers=cashier,
                       json={"opening_float": "0"}).status_code == 409
    p = _product(client, admin, "CashProd", "100.00")  # total 110
    o = _order(client, cashier, p["id"])
    client.post(f"/api/orders/{o['id']}/transition", headers=cashier,
                json={"to_status": "CONFIRMED"})
    r = client.post(f"/api/orders/{o['id']}/payments", headers=cashier,
                    json={"method": "CASH", "amount": "110.00"})
    assert r.status_code == 201 and r.json()["payment_status"] == "PAID"
    # card payment does not touch drawer
    o2 = _order(client, cashier, p["id"])
    client.post(f"/api/orders/{o2['id']}/transition", headers=cashier,
                json={"to_status": "CONFIRMED"})
    client.post(f"/api/orders/{o2['id']}/payments", headers=cashier,
                json={"method": "CARD", "amount": "110.00"})
    # expense movement
    r = client.post(f"/api/cash/sessions/{sid}/movements", headers=cashier,
                    json={"movement_type": "EXPENSE", "amount": "30.00",
                          "reason": "Achat pain"})
    assert r.status_code == 201, r.text
    # expected = 200 float + 110 cash - 30 expense = 280
    assert r.json()["expected_cash"] == "280.00"
    assert r.json()["card_sales"] == "110.00"
    z = client.get(f"/api/cash/sessions/{sid}/z-report", headers=cashier).json()
    assert z["payments_by_method"]["CASH"] == "110.00"
    assert z["orders_count"] == 2
    # close with counted 275 -> variance -5
    r = client.post(f"/api/cash/sessions/{sid}/close", headers=cashier,
                    json={"counted_cash": "275.00"})
    assert r.status_code == 200, r.text
    assert r.json()["variance"] == "-5.00" and r.json()["status"] == "CLOSED"
    # cannot close twice, cannot add movement to closed session
    assert client.post(f"/api/cash/sessions/{sid}/close", headers=cashier,
                       json={"counted_cash": "275"}).status_code == 409
    assert client.post(f"/api/cash/sessions/{sid}/movements", headers=cashier,
                       json={"movement_type": "IN", "amount": "10",
                             "reason": "x"}).status_code == 409


def test_refund_is_negative_payment_never_deleted(client, admin, manager, cashier):
    p = _product(client, admin, "RefundProd", "50.00")  # total 55
    o = _order(client, cashier, p["id"])
    client.post(f"/api/orders/{o['id']}/transition", headers=cashier,
                json={"to_status": "CONFIRMED"})
    client.post(f"/api/orders/{o['id']}/payments", headers=cashier,
                json={"method": "CASH", "amount": "55.00"})
    # cashier lacks payments.refund
    assert client.post(f"/api/orders/{o['id']}/refund", headers=cashier,
                       json={"amount": "10", "method": "CASH",
                             "reason": "erreur"}).status_code == 403
    # refund more than paid rejected
    assert client.post(f"/api/orders/{o['id']}/refund", headers=manager,
                       json={"amount": "60", "method": "CASH",
                             "reason": "erreur"}).status_code == 422
    r = client.post(f"/api/orders/{o['id']}/refund", headers=manager,
                    json={"amount": "55.00", "method": "CASH",
                          "reason": "Client insatisfait"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["amount_paid"] == "0.00" and body["payment_status"] == "REFUNDED"
    assert len(body["payments"]) == 2  # original kept + negative refund row
    assert body["payments"][1]["amount"] == "-55.00"
    assert body["payments"][1]["reason"] == "Client insatisfait"


def test_customers_crud_loyalty_earn_and_redeem(client, admin, manager, cashier, kitchen):
    assert client.get("/api/customers", headers=kitchen).status_code == 403
    r = client.post("/api/customers", headers=cashier,
                    json={"name": "Yasmine Test", "phone": "0612345678"})
    assert r.status_code == 201, r.text
    cid = r.json()["id"]
    # duplicate phone rejected
    assert client.post("/api/customers", headers=cashier,
                       json={"name": "Autre", "phone": "0612345678"}
                       ).status_code == 409
    p = _product(client, admin, "LoyaltyProd", "100.00")  # total 110 -> 11 pts
    o = _order(client, cashier, p["id"], customer_id=cid)
    assert o["customer_id"] == cid and o["customer_name"] == "Yasmine Test"
    for to in ("CONFIRMED", "SENT_TO_KITCHEN", "PREPARING", "READY",
               "SERVED", "COMPLETED"):
        h = kitchen if to in ("PREPARING", "READY") else cashier
        rr = client.post(f"/api/orders/{o['id']}/transition", headers=h,
                         json={"to_status": to})
        assert rr.status_code == 200, (to, rr.text)
    detail = client.get(f"/api/customers/{cid}", headers=cashier).json()
    assert detail["loyalty_points"] == 11
    assert detail["orders_count"] == 1 and detail["total_spent"] == "110.00"
    assert detail["orders"][0]["order_number"] == o["order_number"]
    assert detail["loyalty_transactions"][0]["points_delta"] == 11
    # redeem more than balance rejected; cashier cannot adjust (no loyalty.adjust)
    assert client.post(f"/api/customers/{cid}/loyalty", headers=cashier,
                       json={"points_delta": -5, "reason": "x"}
                       ).status_code == 403
    assert client.post(f"/api/customers/{cid}/loyalty", headers=manager,
                       json={"points_delta": -20, "reason": "x"}
                       ).status_code == 422
    r = client.post(f"/api/customers/{cid}/loyalty", headers=manager,
                    json={"points_delta": -10, "reason": "Réduction fidélité"})
    assert r.status_code == 200 and r.json()["loyalty_points"] == 1
    # invalid customer on order rejected
    assert client.post("/api/orders", headers=cashier,
                       json={"order_type": "TAKEAWAY", "customer_id": 999999,
                             "items": [{"product_id": p["id"], "quantity": 1}]}
                       ).status_code == 422


def test_delivery_zones_fee_lifecycle_and_driver_scope(client, admin, manager, cashier):
    driver = login(client, "driver", "Driver123!")
    drivers = client.get("/api/delivery/drivers", headers=cashier).json()
    driver_id = next(d["id"] for d in drivers if d["username"] == "driver")
    r = client.post("/api/delivery/zones", headers=manager,
                    json={"name": "Zone Test M4", "fee": "15.00",
                          "min_order": "50", "estimated_minutes": 40})
    assert r.status_code == 201, r.text
    zid = r.json()["id"]
    assert client.post("/api/delivery/zones", headers=manager,
                       json={"name": "Zone Test M4"}).status_code == 409
    p = _product(client, admin, "DeliveryProd", "100.00")  # 110 + 15 fee = 125
    o = _order(client, cashier, p["id"], order_type="DELIVERY")
    r = client.post("/api/delivery", headers=cashier,
                    json={"order_id": o["id"], "zone_id": zid,
                          "address": "Rue Test 1, Safi", "phone": "0600000000",
                          "payment_on_delivery": True})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["status"] == "PENDING" and d["fee"] == "15.00"
    order = client.get(f"/api/orders/{o['id']}", headers=cashier).json()
    assert order["delivery_fee"] == "15.00" and order["total"] == "125.00"
    # duplicate delivery rejected
    assert client.post("/api/delivery", headers=cashier,
                       json={"order_id": o["id"], "address": "x"}
                       ).status_code == 409
    # invalid transition PENDING -> DELIVERED
    assert client.post(f"/api/delivery/{d['id']}/transition", headers=cashier,
                       json={"to_status": "DELIVERED"}).status_code == 409
    # assign non-driver (cashier user) rejected
    users = client.get("/api/delivery/drivers", headers=cashier).json()
    assert all(u["username"] != "cashier" for u in users)
    r = client.post(f"/api/delivery/{d['id']}/assign", headers=cashier,
                    json={"driver_id": driver_id})
    assert r.status_code == 200 and r.json()["status"] == "ASSIGNED"
    # driver sees own delivery, advances lifecycle
    mine = client.get("/api/delivery", headers=driver).json()
    assert any(x["id"] == d["id"] for x in mine)
    for to in ("PICKED_UP", "ON_THE_WAY", "DELIVERED"):
        rr = client.post(f"/api/delivery/{d['id']}/transition", headers=driver,
                         json={"to_status": to})
        assert rr.status_code == 200, (to, rr.text)
    assert rr.json()["delivered_at"] is not None
    # terminal state rejects further transitions
    assert client.post(f"/api/delivery/{d['id']}/transition", headers=driver,
                       json={"to_status": "FAILED"}).status_code == 409


def test_delivery_min_order_enforced(client, admin, manager, cashier):
    zones = client.get("/api/delivery/zones", headers=cashier).json()
    zid = next(z["id"] for z in zones if z["name"] == "Zone Test M4")
    p = _product(client, admin, "SmallDeliveryProd", "10.00")  # subtotal 10 < 50
    o = _order(client, cashier, p["id"], order_type="DELIVERY")
    assert client.post("/api/delivery", headers=cashier,
                       json={"order_id": o["id"], "zone_id": zid,
                             "address": "Rue Test 2"}).status_code == 422


def test_employees_shifts_attendance_roles_audit(client, admin, manager, kitchen):
    assert client.get("/api/employees", headers=kitchen).status_code == 403
    # manager can create employee without account
    r = client.post("/api/employees", headers=manager,
                    json={"full_name": "Omar Employe", "position": "Serveur",
                          "base_salary": "3500"})
    assert r.status_code == 201, r.text
    eid = r.json()["id"]
    # manager cannot create login account (users.manage is admin/owner)
    assert client.post("/api/employees", headers=manager,
                       json={"full_name": "X", "username": "xuser",
                             "password": "Password123!",
                             "roles": ["WAITER"]}).status_code == 403
    # admin creates employee + account with role
    r = client.post("/api/employees", headers=admin,
                    json={"full_name": "Sara Serveuse", "position": "Serveuse",
                          "username": "sara", "password": "Sara12345!",
                          "roles": ["WAITER"]})
    assert r.status_code == 201, r.text
    sara = r.json()
    assert sara["username"] == "sara" and sara["roles"] == ["WAITER"]
    sara_h = login(client, "sara", "Sara12345!")
    assert client.get("/api/auth/me", headers=sara_h).status_code == 200
    # role change requires users.manage, is audited
    assert client.put(f"/api/employees/{sara['id']}/roles", headers=manager,
                      json={"roles": ["CASHIER"]}).status_code == 403
    r = client.put(f"/api/employees/{sara['id']}/roles", headers=admin,
                   json={"roles": ["CASHIER", "WAITER"]})
    assert r.status_code == 200 and set(r.json()["roles"]) == {"CASHIER", "WAITER"}
    assert client.put(f"/api/employees/{sara['id']}/roles", headers=admin,
                      json={"roles": ["NOPE"]}).status_code == 422
    audit = client.get("/api/audit", headers=admin).json()
    assert any(a["action"] == "employee_roles_changed" for a in audit)
    # shifts: overlap rejected, invalid range rejected, cancel works
    sh = {"employee_id": eid, "starts_at": "2026-12-20T08:00:00+00:00",
          "ends_at": "2026-12-20T16:00:00+00:00", "role_label": "Service midi"}
    r = client.post("/api/employees/shifts", headers=manager, json=sh)
    assert r.status_code == 201, r.text
    shift_id = r.json()["id"]
    overlap = dict(sh, starts_at="2026-12-20T12:00:00+00:00",
                   ends_at="2026-12-20T20:00:00+00:00")
    assert client.post("/api/employees/shifts", headers=manager,
                       json=overlap).status_code == 409
    bad = dict(sh, starts_at="2026-12-21T16:00:00+00:00",
               ends_at="2026-12-21T08:00:00+00:00")
    assert client.post("/api/employees/shifts", headers=manager,
                       json=bad).status_code == 422
    r = client.post(f"/api/employees/shifts/{shift_id}/cancel", headers=manager)
    assert r.status_code == 200 and r.json()["status"] == "CANCELLED"
    # attendance clock in/out, double clock-in rejected
    r = client.post("/api/employees/attendance/clock-in", headers=manager,
                    json={"employee_id": eid})
    assert r.status_code == 201, r.text
    assert client.post("/api/employees/attendance/clock-in", headers=manager,
                       json={"employee_id": eid}).status_code == 409
    r = client.post("/api/employees/attendance/clock-out", headers=manager,
                    json={"employee_id": eid})
    assert r.status_code == 200 and r.json()["clock_out"] is not None
    assert r.json()["worked_minutes"] is not None
    assert client.post("/api/employees/attendance/clock-out", headers=manager,
                       json={"employee_id": eid}).status_code == 409
    att = client.get(f"/api/employees/attendance?employee_id={eid}",
                     headers=manager).json()
    assert len(att) == 1
