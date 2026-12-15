from decimal import Decimal
from conftest import login

def test_health(client):
    r=client.get("/api/health"); assert r.status_code==200 and r.json()["status"]=="ok" and r.json()["version"]=="0.7.0"
def test_login_ok_and_me(client,admin):
    r=client.get("/api/auth/me",headers=admin); assert r.status_code==200
    u=r.json(); assert u["username"]=="admin" and "SUPER_ADMIN" in u["roles"] and "products.manage" in u["permissions"]
def test_login_wrong(client):
    assert client.post("/api/auth/login",json={"username":"admin","password":"wrong"}).status_code==401
def test_rbac_kitchen_cannot_create_product_or_pay(client,kitchen):
    cats=client.get("/api/categories",headers=kitchen).json()
    r=client.post("/api/products",headers=kitchen,json={"name":"X","category_id":cats[0]["id"],"price":"10"})
    assert r.status_code==403
    assert client.post("/api/orders/1/payments",headers=kitchen,json={"method":"CASH","amount":"1"}).status_code==403
    assert client.get("/api/audit",headers=kitchen).status_code==403
def test_product_crud_and_soft_delete(client,admin):
    cats=client.get("/api/categories",headers=admin).json(); assert len(cats)>=4
    r=client.post("/api/products",headers=admin,json={"name":"Test Tajine","category_id":cats[1]["id"],"price":"50.00","tax_rate":"10"})
    assert r.status_code==201,r.text; pid=r.json()["id"]; assert r.json()["price"]=="50.00"
    r=client.put(f"/api/products/{pid}",headers=admin,json={"price":"55.00"}); assert r.json()["price"]=="55.00"
    assert any(p["id"]==pid for p in client.get("/api/products?search=Test%20Tajine",headers=admin).json())
    assert client.delete(f"/api/products/{pid}",headers=admin).status_code==200
    assert client.get(f"/api/products/{pid}",headers=admin).status_code==404
def _product(client,admin,name="OrderProd",price="100.00"):
    cats=client.get("/api/categories",headers=admin).json()
    return client.post("/api/products",headers=admin,json={"name":name,"category_id":cats[1]["id"],"price":price,"tax_rate":"10"}).json()
def test_order_totals_tax_discount(client,admin,manager):
    p=_product(client,admin,"TotalsProd","100.00")
    # 2x100=200 subtotal, tax 20, discount 10% of 220=22, total 198
    r=client.post("/api/orders",headers=manager,json={"order_type":"DINE_IN","table_number":"5","discount_percent":"10","items":[{"product_id":p["id"],"quantity":2}]})
    assert r.status_code==201,r.text; o=r.json()
    assert o["subtotal"]=="200.00" and o["tax_total"]=="20.00" and o["discount_total"]=="22.00" and o["total"]=="198.00"
    assert o["status"]=="DRAFT" and o["order_number"].startswith("CMD-")
    assert o["items"][0]["name"]=="TotalsProd" and o["items"][0]["unit_price"]=="100.00"
def test_order_rejects_bad_qty_and_unavailable(client,admin,manager):
    p=_product(client,admin,"BadQtyProd","10.00")
    assert client.post("/api/orders",headers=manager,json={"order_type":"TAKEAWAY","items":[{"product_id":p["id"],"quantity":0}]}).status_code==422
    client.put(f"/api/products/{p['id']}",headers=admin,json={"is_available":False})
    assert client.post("/api/orders",headers=manager,json={"order_type":"TAKEAWAY","items":[{"product_id":p["id"],"quantity":1}]}).status_code==422
def test_discount_requires_permission(client,admin,cashier):
    p=_product(client,admin,"DiscProd","10.00")
    assert client.post("/api/orders",headers=cashier,json={"order_type":"TAKEAWAY","discount_percent":"5","items":[{"product_id":p["id"],"quantity":1}]}).status_code==403
def test_invalid_transition_409_and_cancel_rules(client,admin,manager):
    p=_product(client,admin,"TransProd","10.00")
    o=client.post("/api/orders",headers=manager,json={"order_type":"TAKEAWAY","items":[{"product_id":p["id"],"quantity":1}]}).json()
    assert client.post(f"/api/orders/{o['id']}/transition",headers=manager,json={"to_status":"READY"}).status_code==409
    assert client.post(f"/api/orders/{o['id']}/transition",headers=manager,json={"to_status":"CANCELLED"}).status_code==422
    r=client.post(f"/api/orders/{o['id']}/transition",headers=manager,json={"to_status":"CANCELLED","reason":"client parti"})
    assert r.status_code==200 and r.json()["status"]=="CANCELLED"
def test_full_workflow_split_payment_receipt_dashboard_audit(client,admin,manager,cashier,kitchen):
    p=_product(client,admin,"WorkflowProd","50.00")  # total 55 with 10% tax
    o=client.post("/api/orders",headers=cashier,json={"order_type":"DINE_IN","table_number":"3","items":[{"product_id":p["id"],"quantity":1}]}).json()
    oid=o["id"]; assert o["total"]=="55.00"
    for to,h in [("CONFIRMED",cashier),("SENT_TO_KITCHEN",cashier),("PREPARING",kitchen),("READY",kitchen),("SERVED",cashier)]:
        r=client.post(f"/api/orders/{oid}/transition",headers=h,json={"to_status":to}); assert r.status_code==200,(to,r.text)
    # overpayment rejected
    assert client.post(f"/api/orders/{oid}/payments",headers=cashier,json={"method":"CASH","amount":"56"}).status_code==422
    r=client.post(f"/api/orders/{oid}/payments",headers=cashier,json={"method":"CASH","amount":"20"})
    assert r.status_code==201 and r.json()["payment_status"]=="PARTIAL" and r.json()["amount_paid"]=="20.00"
    r=client.post(f"/api/orders/{oid}/payments",headers=cashier,json={"method":"CARD","amount":"35"})
    assert r.json()["payment_status"]=="PAID" and r.json()["status"]=="SERVED"  # explicit completion
    rec=client.get(f"/api/orders/{oid}/receipt",headers=cashier).json()
    assert rec["restaurant"]["currency"]=="MAD" and rec["total"]=="55.00" and len(rec["payments"])==2 and rec["items"][0]["name"]=="WorkflowProd"
    r=client.post(f"/api/orders/{oid}/transition",headers=cashier,json={"to_status":"COMPLETED"}); assert r.status_code==200
    dash=client.get("/api/dashboard/summary",headers=manager).json()
    assert Decimal(dash["today_revenue"])>=Decimal("55.00") and dash["today_orders"]>=1 and dash["low_stock_alerts"]==[] and dash["currency"]=="MAD"
    assert any(x["name"]=="WorkflowProd" for x in dash["popular_products"])
    audit=client.get("/api/audit",headers=admin).json(); actions={a["action"] for a in audit}
    assert {"login_success","order_created","payment_created","product_created"} <= actions
def test_change_password_and_logout_revocation(client):
    h=login(client,"manager","Manager123!")
    assert client.post("/api/auth/change-password",headers=h,json={"current_password":"Manager123!","new_password":"Manager456!"}).status_code==200
    h2=login(client,"manager","Manager456!")
    assert client.post("/api/auth/change-password",headers=h2,json={"current_password":"Manager456!","new_password":"Manager123!"}).status_code==200
    assert client.post("/api/auth/logout",headers=h2).json()=={"ok":True}
    assert client.get("/api/auth/me",headers=h2).status_code==401
def test_lockout_after_5_failures(client):
    for _ in range(5):
        assert client.post("/api/auth/login",json={"username":"waiter","password":"nope"}).status_code==401
    # correct password now locked -> 423
    assert client.post("/api/auth/login",json={"username":"waiter","password":"Waiter123!"}).status_code==423
