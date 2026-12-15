"""Milestone 8: hardware printing/barcode, setup wizard, dashboard charts,
offline POS idempotency, report e-mail (simulated + SMTP adapter + scheduler).
"""
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from conftest import login


def _fresh_user(client, admin, role):
    username = f"m8-{role.lower()}-{uuid.uuid4().hex[:6]}"
    r = client.post("/api/employees", headers=admin, json={
        "full_name": f"M8 {role}", "username": username,
        "password": "M8Pass123!", "roles": [role]})
    assert r.status_code == 201, r.text
    return login(client, username, "M8Pass123!")


def _reset_hardware(client, manager):
    r = client.put("/api/hardware/config", headers=manager, json={
        "mode": "simulated", "printer_host": "", "printer_port": 9100,
        "kitchen_printer_host": "", "kitchen_printer_port": 9100,
        "paper_width_mm": 80, "cash_drawer_enabled": False})
    assert r.status_code == 200, r.text
    return r.json()


def _product(client, admin, name, price="50.00", barcode=None):
    cats = client.get("/api/categories", headers=admin).json()
    payload = {"name": name, "category_id": cats[1]["id"],
               "price": price, "tax_rate": "10"}
    if barcode:
        payload["barcode"] = barcode
    r = client.post("/api/products", headers=admin, json=payload)
    assert r.status_code == 201, r.text
    return r.json()


def _order(client, cashier, product_id, quantity=2, **extra):
    payload = {"order_type": "TAKEAWAY",
               "items": [{"product_id": product_id, "quantity": quantity}]}
    payload.update(extra)
    r = client.post("/api/orders", headers=cashier, json=payload)
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- hardware
def test_hardware_rbac_and_simulated_test_print(client, admin, manager,
                                                cashier, kitchen):
    _reset_hardware(client, manager)
    waiter = _fresh_user(client, admin, "WAITER")
    stock = _fresh_user(client, admin, "INVENTORY_MANAGER")
    # kitchen + waiter may print but not view/manage config
    for headers in (kitchen, waiter):
        r = client.post("/api/hardware/test-print", headers=headers,
                        json={"target": "kitchen"})
        assert r.status_code == 200, r.text
        job = r.json()
        assert job["kind"] == "TEST" and job["target"] == "kitchen"
        assert job["status"] == "SIMULATED"  # never SENT in simulated mode
        assert job["sent_at"] is None and job["error"] is None
        assert "Test impression" in job["payload_text"]
        assert client.get("/api/hardware/config",
                          headers=headers).status_code == 403
        assert client.put("/api/hardware/config", headers=headers,
                          json={"mode": "network"}).status_code == 403
        assert client.get("/api/hardware/status",
                          headers=headers).status_code == 403
    # cashier: view + print, but drawer (manage) is forbidden
    status = client.get("/api/hardware/status", headers=cashier)
    assert status.status_code == 200
    body = status.json()
    assert body["mode"] == "simulated" and body["paper_width_mm"] == 80
    assert body["receipt_printer"] == {"host": "", "port": 9100,
                                       "configured": False}
    assert body["recent_jobs"] and body["recent_jobs"][0]["kind"] == "TEST"
    assert client.post("/api/hardware/cash-drawer/open",
                       headers=cashier).status_code == 403
    # roles without any hardware permission
    assert client.post("/api/hardware/test-print", headers=stock,
                       json={"target": "receipt"}).status_code == 403
    assert client.get("/api/hardware/jobs",
                      headers=stock).status_code == 403
    # invalid target + config validation
    assert client.post("/api/hardware/test-print", headers=manager,
                       json={"target": "bar"}).status_code == 422
    for bad in ({"mode": "usb"}, {"printer_port": 0},
                {"kitchen_printer_port": 70000}, {"paper_width_mm": 70}):
        assert client.put("/api/hardware/config", headers=manager,
                          json=bad).status_code == 422, bad
    config = client.get("/api/hardware/config", headers=manager).json()
    assert config["mode"] == "simulated"  # bad updates changed nothing


def test_print_receipt_and_kitchen_jobs(client, admin, manager, cashier,
                                        kitchen):
    _reset_hardware(client, manager)
    product = _product(client, admin, "M8 Tajine Print", "50.00")
    order = _order(client, cashier, product["id"], quantity=2)
    assert order["total"] == "110.00"
    r = client.post(f"/api/hardware/orders/{order['id']}/print-receipt",
                    headers=cashier)
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["kind"] == "RECEIPT" and job["status"] == "SIMULATED"
    assert job["order_id"] == order["id"]
    assert order["order_number"] in job["payload_text"]
    assert "110.00" in job["payload_text"]
    assert "M8 Tajine Print" in job["payload_text"]
    r = client.post(f"/api/hardware/orders/{order['id']}/print-kitchen",
                    headers=kitchen)
    assert r.status_code == 200, r.text
    job = r.json()
    assert job["kind"] == "KITCHEN" and job["target"] == "kitchen"
    assert job["status"] == "SIMULATED"
    assert order["order_number"] in job["payload_text"]
    assert "2 x M8 Tajine Print" in job["payload_text"]
    assert client.post("/api/hardware/orders/999999/print-receipt",
                       headers=cashier).status_code == 404
    jobs = client.get("/api/hardware/jobs", headers=cashier).json()
    assert {j["id"] for j in jobs} >= {job["id"]}
    assert all(set(j) == {"id", "kind", "target", "status", "order_id",
                          "payload_text", "error", "created_by",
                          "created_at", "sent_at"} for j in jobs)


def test_cash_drawer_disabled_then_enabled_with_audit(client, manager):
    _reset_hardware(client, manager)
    assert client.post("/api/hardware/cash-drawer/open",
                       headers=manager).status_code == 409
    r = client.put("/api/hardware/config", headers=manager,
                   json={"cash_drawer_enabled": True})
    assert r.status_code == 200 and r.json()["cash_drawer_enabled"] is True
    try:
        r = client.post("/api/hardware/cash-drawer/open", headers=manager)
        assert r.status_code == 200, r.text
        job = r.json()
        assert job["kind"] == "CASH_DRAWER" and job["status"] == "SIMULATED"
        audit_rows = client.get("/api/audit", headers=manager).json()
        assert any(row["action"] == "cash_drawer_opened"
                   and row["entity_id"] == str(job["id"])
                   for row in audit_rows)
    finally:
        _reset_hardware(client, manager)


def test_barcode_lookup_and_duplicate_barcode(client, admin, cashier,
                                              kitchen):
    product = _product(client, admin, "M8 Barcode Prod", "20.00",
                       barcode="4006381333931")  # valid EAN-13
    assert product["barcode"] == "4006381333931"
    r = client.post("/api/hardware/barcode/lookup", headers=cashier,
                    json={"code": "4006381333931"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["code"] == "4006381333931"
    assert body["checksum_valid"] is True
    assert body["product"]["id"] == product["id"]
    # unknown but well-formed, and invalid formats
    assert client.post("/api/hardware/barcode/lookup", headers=cashier,
                       json={"code": "96385074"}).status_code == 404
    for bad in ("!!", "ab", "has space123", ""):
        assert client.post("/api/hardware/barcode/lookup", headers=cashier,
                           json={"code": bad}).status_code == 422, bad
    # kitchen has hardware.print only, not hardware.view
    assert client.post("/api/hardware/barcode/lookup", headers=kitchen,
                       json={"code": "4006381333931"}).status_code == 403
    # duplicate barcode on create and on update of another product
    cats = client.get("/api/categories", headers=admin).json()
    r = client.post("/api/products", headers=admin, json={
        "name": "M8 Barcode Dup", "category_id": cats[1]["id"],
        "price": "10.00", "barcode": "4006381333931"})
    assert r.status_code == 409
    other = _product(client, admin, "M8 Barcode Other", "10.00")
    assert other["barcode"] is None
    assert client.put(f"/api/products/{other['id']}", headers=admin,
                      json={"barcode": "4006381333931"}).status_code == 409
    # same product keeping its own barcode is fine
    r = client.put(f"/api/products/{product['id']}", headers=admin,
                   json={"barcode": "4006381333931"})
    assert r.status_code == 200


def test_escpos_bytes_and_barcode_validation_unit():
    from app.services.hardware import (ESC_CUT, ESC_DRAWER_KICK, ESC_INIT,
                                       build_escpos, validate_barcode)
    payload = build_escpos("Café 110.00", cut=True, drawer=True)
    assert payload.startswith(ESC_INIT)
    assert "Café".encode("cp1252") in payload
    assert ESC_DRAWER_KICK in payload
    assert payload.endswith(ESC_CUT)
    plain = build_escpos("x", cut=False, drawer=False)
    assert ESC_CUT not in plain and ESC_DRAWER_KICK not in plain
    assert validate_barcode("4006381333931")["checksum_valid"] is True
    assert validate_barcode("96385074")["format"] == "EAN-8"
    assert validate_barcode("036000291452")["format"] == "UPC-A"
    assert validate_barcode("4006381333932")["checksum_valid"] is False
    internal = validate_barcode("REF-123".replace("-", ""))
    assert internal["format"] == "INTERNAL"
    assert internal["checksum_valid"] is False
    with pytest.raises(ValueError):
        validate_barcode("no spaces allowed!")


def test_network_printer_failure_records_failed_job(client, manager,
                                                    monkeypatch):
    monkeypatch.setenv("PRINTER_TIMEOUT_SECONDS", "1")
    r = client.put("/api/hardware/config", headers=manager, json={
        "mode": "network", "printer_host": "127.0.0.1",
        "printer_port": 59999})
    assert r.status_code == 200, r.text
    try:
        r = client.post("/api/hardware/test-print", headers=manager,
                        json={"target": "receipt"})
        assert r.status_code == 200, r.text  # job object, no exception leak
        job = r.json()
        assert job["status"] == "FAILED"
        assert job["error"] and "127.0.0.1" in job["error"]
        assert job["sent_at"] is None
        # network mode without a host configured also fails as a job
        client.put("/api/hardware/config", headers=manager,
                   json={"kitchen_printer_host": ""})
        job = client.post("/api/hardware/test-print", headers=manager,
                          json={"target": "kitchen"}).json()
        assert job["status"] == "FAILED"
        assert "not configured" in job["error"]
    finally:
        _reset_hardware(client, manager)


# ------------------------------------------------------------------- setup
def test_setup_status_seeded_and_initialize_conflict(client, manager,
                                                     kitchen):
    r = client.get("/api/setup/status")  # public, no token
    assert r.status_code == 200
    body = r.json()
    assert body["needs_setup"] is False  # seeded DB already has users
    assert body["has_admin"] is True
    assert body["restaurant"]["name"]
    assert body["restaurant"]["currency"]
    r = client.post("/api/setup/initialize", json={
        "restaurant": {"name": "Nouveau Resto"},
        "admin": {"username": "boss", "full_name": "Boss",
                  "password": "BossPass123!"}})
    assert r.status_code == 409
    # profile: any authenticated user reads, restaurant.manage writes
    assert client.get("/api/setup/restaurant",
                      headers=kitchen).status_code == 200
    assert client.put("/api/setup/restaurant", headers=kitchen,
                      json={"name": "Hack"}).status_code == 403
    before = client.get("/api/setup/restaurant", headers=manager).json()
    try:
        r = client.put("/api/setup/restaurant", headers=manager, json={
            "name": "Resto M8", "currency": "mad",
            "receipt_footer": "Merci M8 !"})
        assert r.status_code == 200, r.text
        assert r.json()["name"] == "Resto M8"
        assert r.json()["currency"] == "MAD"
        assert client.put("/api/setup/restaurant", headers=manager,
                          json={"email": "not-an-email"}).status_code == 422
    finally:
        client.put("/api/setup/restaurant", headers=manager, json={
            "name": before["name"], "address": before["address"],
            "phone": before["phone"], "email": before["email"],
            "currency": before["currency"],
            "receipt_footer": before["receipt_footer"]})


def test_initialize_system_on_fresh_db(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database.base import Base
    import app.models  # noqa: F401  (register tables)
    from app.core.security import verify_password
    from app.models import Product, Role, User
    from app.services.setup import (AlreadyInitializedError, initialize_system,
                                    setup_status)

    engine = create_engine(f"sqlite:///{tmp_path}/fresh.db")
    Base.metadata.create_all(bind=engine)
    db = sessionmaker(bind=engine)()
    try:
        status = setup_status(db)
        assert status["needs_setup"] is True
        assert status["has_admin"] is False
        assert status["setup_completed"] is False
        user, profile = initialize_system(
            db,
            {"name": "Resto Frais", "address": "1 rue Test",
             "phone": "0600000000", "email": "resto@example.com",
             "currency": "MAD", "receipt_footer": "À bientôt"},
            {"username": "patron", "full_name": "Patron",
             "password": "Patron123!"})
        db.commit()
        assert profile["name"] == "Resto Frais"
        assert user.role_names == ["SUPER_ADMIN"]
        assert "hardware.manage" in user.permission_names
        assert "reports.email" in user.permission_names
        assert "restaurant.manage" in user.permission_names
        assert verify_password("Patron123!", user.password_hash)
        assert db.query(Role).count() == 8
        assert db.query(User).count() == 1  # no demo users
        assert db.query(Product).count() == 0  # no demo data
        status = setup_status(db)
        assert status["needs_setup"] is False
        assert status["has_admin"] is True
        assert status["setup_completed"] is True
        assert status["restaurant"]["receipt_footer"] == "À bientôt"
        with pytest.raises(AlreadyInitializedError):
            initialize_system(
                db, {"name": "Autre"},
                {"username": "autre", "password": "Autre123!"})
        db.rollback()
    finally:
        db.close()
        engine.dispose()


# ------------------------------------------------- dashboard + idempotency
def test_dashboard_chart_fields_reconcile(client, manager):
    r = client.get("/api/dashboard/summary", headers=manager)
    assert r.status_code == 200, r.text
    body = r.json()
    days = body["revenue_last_7_days"]
    assert len(days) == 7
    assert days[-1]["day"] == datetime.now(timezone.utc).date().isoformat()
    assert [d["day"] for d in days] == sorted(d["day"] for d in days)
    for day in days:
        Decimal(day["revenue"])  # money string
        assert isinstance(day["orders"], int)
    total_orders = len(client.get("/api/orders", headers=manager).json())
    assert sum(s["count"] for s in body["orders_by_status"]) == total_orders
    assert {s["status"] for s in body["orders_by_status"]} >= {
        "DRAFT", "COMPLETED", "CANCELLED"}
    methods_total = sum((Decimal(m["amount"])
                         for m in body["payment_methods_today"]),
                        Decimal("0"))
    assert methods_total == Decimal(body["today_revenue"])
    tables = body["tables"]
    assert tables["total"] == (tables["free"] + tables["occupied"]
                               + tables["reserved"]
                               + tables["bill_requested"]
                               + tables["out_of_service"])
    assert tables["total"] == len(
        client.get("/api/tables", headers=manager).json())


def test_pos_idempotency_key_returns_same_order(client, admin, cashier):
    product = _product(client, admin, "M8 Idempotent Prod", "30.00")
    key = f"pos-{uuid.uuid4().hex}"
    first = _order(client, cashier, product["id"], quantity=1,
                   idempotency_key=key)
    replay = _order(client, cashier, product["id"], quantity=1,
                    idempotency_key=key)
    assert replay["id"] == first["id"]
    assert replay["order_number"] == first["order_number"]
    # replay is returned before item validation (offline retry safety)
    replay2 = client.post("/api/orders", headers=cashier, json={
        "order_type": "TAKEAWAY", "idempotency_key": key,
        "items": [{"product_id": 999999, "quantity": 1}]})
    assert replay2.status_code == 201
    assert replay2.json()["id"] == first["id"]
    orders = client.get("/api/orders", headers=cashier).json()
    assert sum(1 for o in orders
               if o["order_number"] == first["order_number"]) == 1


# ------------------------------------------------------------ report email
def _reset_email_settings(client, manager):
    r = client.put("/api/reports/email-settings", headers=manager, json={
        "enabled": False, "recipients": [], "frequency": "daily",
        "hour": 8})
    assert r.status_code == 200, r.text
    return r.json()


def test_report_email_settings_rbac_and_validation(client, manager, cashier,
                                                   kitchen):
    _reset_email_settings(client, manager)
    for headers in (cashier, kitchen):
        assert client.get("/api/reports/email-settings",
                          headers=headers).status_code == 403
        assert client.put("/api/reports/email-settings", headers=headers,
                          json={"enabled": True}).status_code == 403
        assert client.post("/api/reports/email/send-now",
                           headers=headers, json={}).status_code == 403
    body = client.get("/api/reports/email-settings",
                      headers=manager).json()
    assert body["enabled"] is False and body["recipients"] == []
    assert body["frequency"] == "daily" and body["hour"] == 8
    assert body["mode"] in ("simulated", "smtp")
    for bad in ({"recipients": ["not-an-email"]},
                {"frequency": "monthly"}, {"hour": 24}, {"hour": -1}):
        assert client.put("/api/reports/email-settings", headers=manager,
                          json=bad).status_code == 422, bad
    r = client.put("/api/reports/email-settings", headers=manager, json={
        "enabled": True, "recipients": ["boss@example.com"],
        "frequency": "weekly", "hour": 7})
    assert r.status_code == 200, r.text
    assert r.json()["recipients"] == ["boss@example.com"]
    assert r.json()["frequency"] == "weekly" and r.json()["hour"] == 7
    _reset_email_settings(client, manager)


def test_report_email_send_now_simulated_writes_eml(client, manager,
                                                    tmp_path, monkeypatch):
    monkeypatch.setenv("REPORT_EMAIL_MODE", "simulated")
    monkeypatch.setenv("REPORT_EMAIL_OUTBOX_DIR", str(tmp_path / "outbox"))
    _reset_email_settings(client, manager)
    # no recipients -> 422, nothing written
    assert client.post("/api/reports/email/send-now", headers=manager,
                       json={}).status_code == 422
    client.put("/api/reports/email-settings", headers=manager, json={
        "enabled": True, "recipients": ["boss@example.com"]})
    try:
        r = client.post("/api/reports/email/send-now", headers=manager,
                        json={})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["status"] == "SIMULATED"  # never claimed SENT
        assert body["adapter"] == "simulated"
        assert body["recipients"] == ["boss@example.com"]
        assert body["filename"].endswith(".csv")
        eml = Path(tmp_path / "outbox" / body["outbox_file"])
        assert eml.is_file()
        content = eml.read_text(encoding="utf-8", errors="replace")
        assert "boss@example.com" in content
        assert body["filename"] in content
        settings_body = client.get("/api/reports/email-settings",
                                   headers=manager).json()
        assert settings_body["mode"] == "simulated"
        assert settings_body["last_sent_on"] == \
            datetime.now(timezone.utc).date().isoformat()
        audit_rows = client.get("/api/audit", headers=manager).json()
        assert any(row["action"] == "report_email_sent"
                   and row["metadata"].get("status") == "SIMULATED"
                   for row in audit_rows)
    finally:
        _reset_email_settings(client, manager)


def test_smtp_adapter_with_fake_smtplib(monkeypatch):
    import app.services.report_email as report_email

    calls = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            calls["connect"] = (host, port, timeout)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            calls["starttls"] = True

        def login(self, username, password):
            calls["login"] = (username, password)

        def send_message(self, msg):
            calls["message"] = msg

    monkeypatch.setattr(report_email.smtplib, "SMTP", FakeSMTP)
    adapter = report_email.SmtpEmailAdapter(
        host="smtp.example.com", port=587, username="user@example.com",
        password="secret", sender="resto@example.com", use_tls=True)
    result = adapter.send(["boss@example.com"], "Rapport", "Corps",
                          "rapport.csv", b"a;b\n1;2\n")
    assert result == {"status": "SENT", "adapter": "smtp",
                      "outbox_file": None}
    assert calls["connect"][0] == "smtp.example.com"
    assert calls["starttls"] is True
    assert calls["login"] == ("user@example.com", "secret")
    msg = calls["message"]
    assert msg["To"] == "boss@example.com"
    assert msg["Subject"] == "Rapport"
    attachments = list(msg.iter_attachments())
    assert len(attachments) == 1
    assert attachments[0].get_filename() == "rapport.csv"


def test_report_email_due_logic_and_scheduler_summary(client, manager):
    from app.database.session import SessionLocal
    from app.models import AppSetting
    from app.services.report_email import (report_email_due,
                                           update_report_email_settings)
    from app.services.scheduler import run_scheduled_jobs_once

    monday = datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc)
    tuesday = datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc)
    assert monday.weekday() == 0 and tuesday.weekday() == 1
    _reset_email_settings(client, manager)
    db = SessionLocal()
    try:
        # disabled -> never due, scheduler summary reports None
        assert report_email_due(db, monday) is False
        update_report_email_settings(db, {
            "enabled": True, "recipients": ["boss@example.com"],
            "frequency": "daily", "hour": 8})
        # clear any last_sent_on left by the send-now test
        row = db.get(AppSetting, "report_email_last_sent_on")
        if row:
            row.value = ""
        db.commit()
        assert report_email_due(
            db, monday.replace(hour=7)) is False  # hour not reached
        assert report_email_due(db, monday) is True
        assert report_email_due(db, tuesday) is True  # daily: any day
        row = db.get(AppSetting, "report_email_last_sent_on")
        if row is None:
            db.add(AppSetting(key="report_email_last_sent_on",
                              value=monday.date().isoformat()))
        else:
            row.value = monday.date().isoformat()
        db.commit()
        assert report_email_due(db, monday) is False  # already sent today
        update_report_email_settings(db, {"frequency": "weekly"})
        row = db.get(AppSetting, "report_email_last_sent_on")
        row.value = ""
        db.commit()
        assert report_email_due(db, monday) is True   # Monday
        assert report_email_due(db, tuesday) is False  # weekly: Mondays only
    finally:
        db.close()
        _reset_email_settings(client, manager)
    summary = run_scheduled_jobs_once()
    assert summary["report_email_status"] is None  # disabled: not attempted
