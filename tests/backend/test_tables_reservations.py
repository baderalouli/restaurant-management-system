"""Milestone 2: dining areas, tables, reservations, transfer/merge/split."""
from conftest import login

def _area_table(client, admin, suffix):
    area = client.post("/api/areas", headers=admin, json={"name": f"Zone {suffix}"}).json()
    table = client.post("/api/tables", headers=admin,
                        json={"area_id": area["id"], "name": f"T-{suffix}", "capacity": 4}).json()
    return area, table

def _product(client, admin, name, price="100.00"):
    cats = client.get("/api/categories", headers=admin).json()
    return client.post("/api/products", headers=admin,
                       json={"name": name, "category_id": cats[1]["id"], "price": price, "tax_rate": "10"}).json()

def test_seed_areas_tables_and_rbac(client, admin, kitchen):
    areas = client.get("/api/areas", headers=admin).json()
    assert {"Salle principale", "Terrasse"} <= {a["name"] for a in areas}
    tables = client.get("/api/tables", headers=admin).json()
    assert len(tables) >= 6 and all(t["status"] for t in tables)
    # kitchen can view tables but not manage them or reservations
    assert client.get("/api/tables", headers=kitchen).status_code == 200
    assert client.post("/api/areas", headers=kitchen, json={"name": "X"}).status_code == 403
    assert client.get("/api/reservations", headers=kitchen).status_code == 403
    assert client.get("/api/tables").status_code == 401

def test_table_crud_duplicate_and_status_rules(client, admin, manager):
    area, table = _area_table(client, admin, "crud")
    dup = client.post("/api/tables", headers=admin,
                      json={"area_id": area["id"], "name": "T-crud", "capacity": 2})
    assert dup.status_code == 409
    assert client.post("/api/tables", headers=admin,
                       json={"area_id": 99999, "name": "Z", "capacity": 2}).status_code == 422
    r = client.put(f"/api/tables/{table['id']}", headers=manager, json={"capacity": 6})
    assert r.status_code == 200 and r.json()["capacity"] == 6
    assert client.post(f"/api/tables/{table['id']}/status", headers=manager,
                       json={"status": "BOGUS"}).status_code == 422
    r = client.post(f"/api/tables/{table['id']}/status", headers=manager, json={"status": "RESERVED"})
    assert r.json()["status"] == "RESERVED"
    # area with tables cannot be deleted; empty area can
    assert client.delete(f"/api/areas/{area['id']}", headers=admin).status_code == 409
    assert client.delete(f"/api/tables/{table['id']}", headers=admin).status_code == 200
    assert client.delete(f"/api/areas/{area['id']}", headers=admin).status_code == 200

def test_order_on_table_occupies_and_completion_frees(client, admin, cashier):
    _, table = _area_table(client, admin, "occ")
    p = _product(client, admin, "TableProd", "50.00")
    o = client.post("/api/orders", headers=cashier, json={
        "order_type": "DINE_IN", "table_id": table["id"],
        "items": [{"product_id": p["id"], "quantity": 1}]}).json()
    assert o["table_id"] == table["id"] and o["table_number"] == "T-occ"
    t = [x for x in client.get("/api/tables", headers=admin).json() if x["id"] == table["id"]][0]
    assert t["status"] == "OCCUPIED" and t["active_order_id"] == o["id"]
    # cannot free a table with an active order
    assert client.post(f"/api/tables/{table['id']}/status", headers=admin,
                       json={"status": "FREE"}).status_code == 409
    for to in ["CONFIRMED", "SENT_TO_KITCHEN", "PREPARING", "READY", "SERVED", "COMPLETED"]:
        assert client.post(f"/api/orders/{o['id']}/transition", headers=admin,
                           json={"to_status": to}).status_code == 200
    t = [x for x in client.get("/api/tables", headers=admin).json() if x["id"] == table["id"]][0]
    assert t["status"] == "FREE" and t["active_order_id"] is None

def test_reservation_overlap_capacity_and_seat_flow(client, admin, manager):
    _, table = _area_table(client, admin, "resa")
    base = {"customer_name": "Famille Benali", "phone": "0600000000", "party_size": 3,
            "starts_at": "2026-12-20T19:00:00+01:00", "ends_at": "2026-12-20T21:00:00+01:00",
            "table_id": table["id"]}
    r = client.post("/api/reservations", headers=manager, json=base)
    assert r.status_code == 201, r.text; resa = r.json(); assert resa["status"] == "PENDING"
    overlap = dict(base, starts_at="2026-12-20T20:00:00+01:00", ends_at="2026-12-20T22:00:00+01:00")
    assert client.post("/api/reservations", headers=manager, json=overlap).status_code == 409
    too_big = dict(base, party_size=9, starts_at="2026-12-21T19:00:00+01:00",
                   ends_at="2026-12-21T21:00:00+01:00")
    assert client.post("/api/reservations", headers=manager, json=too_big).status_code == 422
    bad_range = dict(base, ends_at="2026-12-20T18:00:00+01:00")
    assert client.post("/api/reservations", headers=manager, json=bad_range).status_code == 422
    # cannot seat a PENDING reservation; confirm then seat -> opens DRAFT order on the table
    assert client.post(f"/api/reservations/{resa['id']}/transition", headers=manager,
                       json={"status": "SEATED"}).status_code == 409
    assert client.post(f"/api/reservations/{resa['id']}/transition", headers=manager,
                       json={"status": "CONFIRMED"}).status_code == 200
    r = client.post(f"/api/reservations/{resa['id']}/transition", headers=manager, json={"status": "SEATED"})
    assert r.status_code == 200, r.text
    seated = r.json(); assert seated["status"] == "SEATED" and seated["order"]["status"] == "DRAFT"
    assert seated["order"]["table_id"] == table["id"] and seated["order"]["total"] == "0.00"
    # add items to the opened order -> totals recomputed server-side (2 x 100 + 10% tax = 220)
    p = _product(client, admin, "SeatProd", "100.00")
    r = client.post(f"/api/orders/{seated['order']['id']}/items", headers=manager,
                    json={"product_id": p["id"], "quantity": 2})
    assert r.status_code == 201 and r.json()["total"] == "220.00"

def test_reservation_cancel_frees_slot(client, admin, manager):
    _, table = _area_table(client, admin, "cancel")
    payload = {"customer_name": "Client A", "party_size": 2,
               "starts_at": "2026-12-22T12:00:00+01:00", "ends_at": "2026-12-22T13:30:00+01:00",
               "table_id": table["id"]}
    resa = client.post("/api/reservations", headers=manager, json=payload).json()
    assert client.post(f"/api/reservations/{resa['id']}/transition", headers=manager,
                       json={"status": "CANCELLED"}).status_code == 200
    # same slot bookable again after cancellation
    assert client.post("/api/reservations", headers=manager, json=payload).status_code == 201

def test_transfer_merge_split(client, admin, manager, cashier):
    _, t1 = _area_table(client, admin, "mv1")
    _, t2 = _area_table(client, admin, "mv2")
    p = _product(client, admin, "MoveProd", "100.00")  # 110 with tax each
    o1 = client.post("/api/orders", headers=cashier, json={
        "order_type": "DINE_IN", "table_id": t1["id"],
        "items": [{"product_id": p["id"], "quantity": 1}, {"product_id": p["id"], "quantity": 1}]}).json()
    assert o1["total"] == "220.00"
    # split one item out -> two orders of 110
    item_id = o1["items"][0]["id"]
    r = client.post(f"/api/orders/{o1['id']}/split", headers=manager, json={"item_ids": [item_id]})
    assert r.status_code == 201, r.text; o2 = r.json(); assert o2["total"] == "110.00"
    assert client.get(f"/api/orders/{o1['id']}", headers=manager).json()["total"] == "110.00"
    # splitting everything is rejected
    remaining = client.get(f"/api/orders/{o1['id']}", headers=manager).json()["items"]
    assert client.post(f"/api/orders/{o1['id']}/split", headers=manager,
                       json={"item_ids": [i["id"] for i in remaining]}).status_code == 422
    # transfer o2 to t2, then merge o2 back into o1
    r = client.post(f"/api/orders/{o2['id']}/transfer-table", headers=manager, json={"table_id": t2["id"]})
    assert r.status_code == 200 and r.json()["table_id"] == t2["id"]
    r = client.post(f"/api/orders/{o1['id']}/merge", headers=manager, json={"source_order_id": o2["id"]})
    assert r.status_code == 200 and r.json()["total"] == "220.00" and len(r.json()["items"]) == 2
    src = client.get(f"/api/orders/{o2['id']}", headers=manager).json()
    assert src["status"] == "CANCELLED"
    # audit trail covers the new actions
    actions = {a["action"] for a in client.get("/api/audit", headers=admin).json()}
    assert {"table_created", "reservation_created", "order_split", "orders_merged",
            "order_transferred"} <= actions
