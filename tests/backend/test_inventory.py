"""Milestone 3: inventory, recipes, suppliers, purchases, deduction."""
from decimal import Decimal
from conftest import login


def _stock(client):
    return login(client, "stock", "Stock123!")


def _make_ingredient(client, headers, name, stock="10", unit="kg", cost="20", min_stock="2"):
    r = client.post("/api/inventory/ingredients", headers=headers, json={
        "name": name, "unit": unit, "initial_stock": stock,
        "min_stock": min_stock, "unit_cost": cost})
    assert r.status_code == 201, r.text
    return r.json()


def _product(client, headers, name):
    r = client.get("/api/products", headers=headers)
    assert r.status_code == 200
    return next(p for p in r.json() if p["name"] == name)


def _complete_order(client, headers, product_id, qty=1, stock_override=False):
    r = client.post("/api/orders", headers=headers, json={
        "order_type": "TAKEAWAY",
        "items": [{"product_id": product_id, "quantity": qty}]})
    assert r.status_code == 201, r.text
    oid = r.json()["id"]
    for to in ["CONFIRMED", "SENT_TO_KITCHEN", "PREPARING", "READY", "SERVED"]:
        r = client.post(f"/api/orders/{oid}/transition", headers=headers,
                        json={"to_status": to})
        assert r.status_code == 200, r.text
    return client.post(f"/api/orders/{oid}/transition", headers=headers,
                       json={"to_status": "COMPLETED",
                             "stock_override": stock_override}), oid


def test_ingredient_crud_and_rbac(client, admin, cashier):
    stock = _stock(client)
    ing = _make_ingredient(client, stock, "Farine M3", stock="10")
    assert ing["current_stock"] == "10.000" and ing["low_stock"] is False
    # duplicate name rejected
    r = client.post("/api/inventory/ingredients", headers=stock, json={
        "name": "Farine M3", "unit": "kg"})
    assert r.status_code == 409
    # invalid unit rejected
    r = client.post("/api/inventory/ingredients", headers=stock, json={
        "name": "X M3", "unit": "parsec"})
    assert r.status_code == 422
    # cashier has no inventory permission
    assert client.get("/api/inventory/ingredients", headers=cashier).status_code == 403
    assert client.get("/api/inventory/ingredients").status_code == 401
    # update min_stock -> low stock flag
    r = client.put(f"/api/inventory/ingredients/{ing['id']}", headers=stock,
                   json={"min_stock": "10"})
    assert r.status_code == 200 and r.json()["low_stock"] is True
    alerts = client.get("/api/inventory/alerts", headers=stock).json()
    assert any(a["id"] == ing["id"] for a in alerts["items"])


def test_stock_movements_and_negative_prevention(client, admin):
    stock = _stock(client)
    ing = _make_ingredient(client, stock, "Huile M3", stock="5")
    iid = ing["id"]
    r = client.post(f"/api/inventory/ingredients/{iid}/movements", headers=stock,
                    json={"movement_type": "OUT", "quantity": "2", "reason": "Cuisine"})
    assert r.status_code == 201 and r.json()["quantity_after"] == "3.000"
    r = client.post(f"/api/inventory/ingredients/{iid}/movements", headers=stock,
                    json={"movement_type": "WASTE", "quantity": "1", "reason": "Renversé"})
    assert r.json()["quantity_after"] == "2.000"
    # negative stock prevented
    r = client.post(f"/api/inventory/ingredients/{iid}/movements", headers=stock,
                    json={"movement_type": "OUT", "quantity": "99", "reason": "Trop"})
    assert r.status_code == 409
    assert client.get(f"/api/inventory/ingredients/{iid}",
                      headers=stock).json()["current_stock"] == "2.000"
    # stock manager lacks override permission
    r = client.post(f"/api/inventory/ingredients/{iid}/movements", headers=stock,
                    json={"movement_type": "OUT", "quantity": "99", "reason": "Trop",
                          "allow_negative": True})
    assert r.status_code == 403
    # admin override works and is audited
    r = client.post(f"/api/inventory/ingredients/{iid}/movements", headers=admin,
                    json={"movement_type": "ADJUSTMENT", "quantity": "-3",
                          "reason": "Inventaire", "allow_negative": True})
    assert r.status_code == 201 and r.json()["quantity_after"] == "-1.000"
    moves = client.get(f"/api/inventory/ingredients/{iid}/movements",
                       headers=stock).json()
    # initial IN + OUT + WASTE + ADJUSTMENT (failed ones wrote nothing)
    assert len(moves) == 4


def test_recipe_cost_and_margin(client, admin):
    stock = _stock(client)
    ing = _make_ingredient(client, stock, "Viande M3", stock="50", cost="80")
    prod = _product(client, admin, "Brochettes Mixtes")  # price 85
    r = client.put(f"/api/recipes/{prod['id']}", headers=stock, json={
        "items": [{"ingredient_id": ing["id"], "quantity": "0.2", "waste_percent": "10"}]})
    assert r.status_code == 200, r.text
    body = r.json()
    # effective 0.22 kg * 80 = 17.60 ; margin 85 - 17.60 = 67.40
    assert body["recipe_cost"] == "17.60"
    assert body["margin"] == "67.40"
    # duplicate ingredient rejected
    r = client.put(f"/api/recipes/{prod['id']}", headers=stock, json={
        "items": [{"ingredient_id": ing["id"], "quantity": "0.1"},
                  {"ingredient_id": ing["id"], "quantity": "0.2"}]})
    assert r.status_code == 422
    # ingredient in recipe cannot be deleted
    assert client.delete(f"/api/inventory/ingredients/{ing['id']}",
                         headers=stock).status_code == 409


def test_order_completion_deducts_stock_atomically(client, admin):
    stock = _stock(client)
    ing = _make_ingredient(client, stock, "Riz M3", stock="10", cost="12")
    prod = _product(client, admin, "Salade Marocaine")
    r = client.put(f"/api/recipes/{prod['id']}", headers=stock, json={
        "items": [{"ingredient_id": ing["id"], "quantity": "0.5", "waste_percent": "0"}]})
    assert r.status_code == 200
    r, oid = _complete_order(client, admin, prod["id"], qty=4)
    assert r.status_code == 200, r.text
    after = client.get(f"/api/inventory/ingredients/{ing['id']}", headers=stock).json()
    assert after["current_stock"] == "8.000"  # 10 - 4*0.5
    moves = client.get(f"/api/inventory/ingredients/{ing['id']}/movements",
                       headers=stock).json()
    deductions = [m for m in moves if m["movement_type"] == "ORDER_DEDUCTION"]
    assert len(deductions) == 1 and deductions[0]["reference_id"] == oid
    # restore empty recipe so other tests using this product are unaffected
    client.put(f"/api/recipes/{prod['id']}", headers=stock, json={"items": []})


def test_insufficient_stock_blocks_completion_then_override(client, admin):
    stock = _stock(client)
    ing = _make_ingredient(client, stock, "Safran M3", stock="0.1", cost="900")
    prod = _product(client, admin, "Cornes de Gazelle")
    client.put(f"/api/recipes/{prod['id']}", headers=stock, json={
        "items": [{"ingredient_id": ing["id"], "quantity": "1"}]})
    r, oid = _complete_order(client, admin, prod["id"], qty=1)
    assert r.status_code == 409, r.text
    # order still SERVED, stock untouched
    assert client.get(f"/api/orders/{oid}", headers=admin).json()["status"] == "SERVED"
    assert client.get(f"/api/inventory/ingredients/{ing['id']}",
                      headers=stock).json()["current_stock"] == "0.100"
    # explicit audited override by admin completes and goes negative
    r = client.post(f"/api/orders/{oid}/transition", headers=admin,
                    json={"to_status": "COMPLETED", "stock_override": True})
    assert r.status_code == 200, r.text
    assert client.get(f"/api/inventory/ingredients/{ing['id']}",
                      headers=stock).json()["current_stock"] == "-0.900"
    client.put(f"/api/recipes/{prod['id']}", headers=stock, json={"items": []})


def test_supplier_and_purchase_receipt_flow(client, admin, cashier):
    stock = _stock(client)
    r = client.post("/api/suppliers", headers=stock, json={
        "name": "Fournisseur M3", "email": "contact@fournisseur.example"})
    assert r.status_code == 201, r.text
    sup = r.json()
    assert client.post("/api/suppliers", headers=cashier,
                       json={"name": "Interdit"}).status_code == 403
    ing = _make_ingredient(client, stock, "Beurre M3", stock="10", cost="40")
    r = client.post("/api/purchases", headers=stock, json={
        "supplier_id": sup["id"],
        "items": [{"ingredient_id": ing["id"], "quantity": "10", "unit_cost": "60"}]})
    assert r.status_code == 201, r.text
    po = r.json()
    assert po["total"] == "600.00" and po["status"] == "DRAFT"
    item_id = po["items"][0]["id"]
    # cannot receive a DRAFT
    r = client.post(f"/api/purchases/{po['id']}/receive", headers=stock,
                    json={"items": [{"item_id": item_id, "quantity": "4"}]})
    assert r.status_code == 409
    assert client.post(f"/api/purchases/{po['id']}/send",
                       headers=stock).json()["status"] == "SENT"
    # over-receipt rejected, nothing applied
    r = client.post(f"/api/purchases/{po['id']}/receive", headers=stock,
                    json={"items": [{"item_id": item_id, "quantity": "11"}]})
    assert r.status_code == 422
    # partial receipt: stock 10 -> 14, weighted cost (10*40+4*60)/14 = 45.7143
    r = client.post(f"/api/purchases/{po['id']}/receive", headers=stock,
                    json={"items": [{"item_id": item_id, "quantity": "4"}]})
    assert r.status_code == 200 and r.json()["status"] == "PARTIALLY_RECEIVED"
    after = client.get(f"/api/inventory/ingredients/{ing['id']}", headers=stock).json()
    assert after["current_stock"] == "14.000"
    assert Decimal(after["unit_cost"]) == Decimal("45.7143")
    # receive rest -> RECEIVED, stock 20
    r = client.post(f"/api/purchases/{po['id']}/receive", headers=stock,
                    json={"items": [{"item_id": item_id, "quantity": "6"}]})
    assert r.json()["status"] == "RECEIVED"
    assert client.get(f"/api/inventory/ingredients/{ing['id']}",
                      headers=stock).json()["current_stock"] == "20.000"
    # valuation + consumption endpoints return real aggregates
    val = client.get("/api/inventory/valuation", headers=stock).json()
    assert Decimal(val["total_value"]) > 0
    cons = client.get("/api/inventory/consumption", headers=stock).json()
    beurre = next(c for c in cons if c["ingredient_id"] == ing["id"])
    assert beurre["purchased"] == "10.000"
