"""Milestone 5: reports reconcile with orders/payments; CSV/PDF export."""
from decimal import Decimal


def _product(client, admin, name, price="100.00"):
    cats = client.get("/api/categories", headers=admin).json()
    return client.post("/api/products", headers=admin,
                       json={"name": name, "category_id": cats[1]["id"],
                             "price": price, "tax_rate": "10"}).json()


def test_sales_report_reconciles_and_exports(client, admin, manager, cashier, kitchen):
    assert client.get("/api/reports/sales", headers=kitchen).status_code == 403
    assert client.get("/api/reports/sales", headers=cashier).status_code == 403
    before = client.get("/api/reports/sales", headers=manager).json()
    p = _product(client, admin, "ReportProd", "100.00")  # 110 with tax
    o = client.post("/api/orders", headers=cashier,
                    json={"order_type": "TAKEAWAY",
                          "items": [{"product_id": p["id"], "quantity": 2}]}
                    ).json()
    assert o["total"] == "220.00"
    client.post(f"/api/orders/{o['id']}/transition", headers=cashier,
                json={"to_status": "CONFIRMED"})
    client.post(f"/api/orders/{o['id']}/payments", headers=cashier,
                json={"method": "CARD", "amount": "220.00"})
    after = client.get("/api/reports/sales", headers=manager).json()
    assert after["orders_count"] == before["orders_count"] + 1
    assert (Decimal(after["revenue"]) - Decimal(before["revenue"])
            == Decimal("220.00"))
    assert (Decimal(after["tax_total"]) - Decimal(before["tax_total"])
            == Decimal("20.00"))
    prod = next(x for x in after["by_product"] if x["name"] == "ReportProd")
    assert prod["quantity"] == 2 and prod["revenue"] == "200.00"
    card = next(x for x in after["by_payment_method"] if x["method"] == "CARD")
    assert Decimal(card["amount"]) >= Decimal("220.00")
    assert after["by_day"] and after["by_category"] and after["by_waiter"]
    # cancelled orders excluded from revenue
    o2 = client.post("/api/orders", headers=cashier,
                     json={"order_type": "TAKEAWAY",
                           "items": [{"product_id": p["id"], "quantity": 1}]}
                     ).json()
    client.post(f"/api/orders/{o2['id']}/transition", headers=manager,
                json={"to_status": "CANCELLED", "reason": "test"})
    final = client.get("/api/reports/sales", headers=manager).json()
    assert final["revenue"] == after["revenue"]
    assert final["orders_count"] == after["orders_count"]
    # invalid period
    assert client.get("/api/reports/sales?date_from=2026-12-31&date_to=2026-12-01",
                      headers=manager).status_code == 422
    # CSV + PDF exports are real files with the figures inside
    r = client.get("/api/reports/sales.csv", headers=manager)
    assert r.status_code == 200 and "text/csv" in r.headers["content-type"]
    assert "ReportProd" in r.text and final["revenue"] in r.text
    r = client.get("/api/reports/sales.pdf", headers=manager)
    assert r.status_code == 200
    assert r.content.startswith(b"%PDF-1.4") and b"%%EOF" in r.content
    assert final["revenue"].encode() in r.content


def test_tax_and_inventory_reports(client, manager, kitchen):
    tax = client.get("/api/reports/tax", headers=manager).json()
    assert Decimal(tax["tax_total"]) > 0
    assert any(r["rate"] == "10.00" for r in tax["by_rate"])
    inv = client.get("/api/reports/inventory", headers=manager).json()
    assert Decimal(inv["total_value"]) > 0 and inv["items"]
    poulet = next(i for i in inv["items"] if i["name"] == "Poulet")
    expected = (Decimal(poulet["current_stock"])
                * Decimal(poulet["unit_cost"])).quantize(Decimal("0.01"))
    assert Decimal(poulet["value"]) == expected
    total = sum((Decimal(i["value"]) for i in inv["items"]), Decimal("0"))
    assert Decimal(inv["total_value"]) == total
    assert client.get("/api/reports/inventory", headers=kitchen).status_code == 403
