"""Milestone 4 routes: cash sessions, customers/loyalty, delivery, employees."""
from decimal import Decimal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import (CashSession, CashMovement, Customer, LoyaltyTransaction,
                        DeliveryZone, Delivery, Employee, Shift, Attendance,
                        Order, User, Role)
from app.schemas import (CashSessionIn, CashMovementIn, CashCloseIn, CustomerIn,
                         CustomerUpdate, LoyaltyIn, DeliveryZoneIn,
                         DeliveryZoneUpdate, DeliveryIn, DeliveryAssignIn,
                         DeliveryTransitionIn, EmployeeIn, EmployeeUpdate,
                         EmployeeRolesIn, ShiftIn, AttendanceIn, money,
                         customer_out, zone_out, delivery_out, employee_out,
                         shift_out, attendance_out, order_out)
from app.core.deps import require_perm, require_any_perm, get_current_user
from app.core.security import hash_password
from app.services import audit, recalc_order
from app.services.operations import session_figures, current_open_session

router = APIRouter(tags=["operations"])


def _iso(v):
    return v.isoformat() if v else None


def _user_name(db, uid):
    u = db.get(User, uid) if uid else None
    return (u.full_name or u.username) if u else None


# ---------------- Cash ----------------
def session_out(db, s):
    f = session_figures(db, s)
    return {"id": s.id, "status": s.status, "opening_float": money(s.opening_float),
            "opened_by": s.opened_by, "opened_by_name": _user_name(db, s.opened_by),
            "opened_at": _iso(s.opened_at), "closed_by": s.closed_by,
            "closed_at": _iso(s.closed_at),
            "counted_cash": money(s.counted_cash) if s.counted_cash is not None else None,
            "expected_cash": money(s.expected_cash) if s.expected_cash is not None
                             else money(f["expected_cash"]),
            "variance": money(s.variance) if s.variance is not None else None,
            "notes": s.notes,
            "cash_sales": money(f["cash_sales"]), "card_sales": money(f["card_sales"]),
            "mixed_sales": money(f["mixed_sales"]), "refunds": money(f["refunds"]),
            "movements_in": money(f["movements_in"]),
            "movements_out": money(f["movements_out"])}


@router.get("/api/cash/sessions")
def list_sessions(status: str | None = None, db: Session = Depends(get_db),
                  user=Depends(require_perm("cash.view"))):
    q = db.query(CashSession)
    if status:
        q = q.filter_by(status=status)
    return [session_out(db, s) for s in q.order_by(CashSession.id.desc()).all()]


@router.get("/api/cash/sessions/current")
def current_session(db: Session = Depends(get_db),
                    user=Depends(require_perm("cash.view"))):
    s = current_open_session(db)
    return session_out(db, s) if s else None


@router.post("/api/cash/sessions", status_code=201)
def open_session(data: CashSessionIn, db: Session = Depends(get_db),
                 user=Depends(require_perm("cash.open"))):
    if current_open_session(db):
        raise HTTPException(409, "A cash session is already open")
    s = CashSession(opening_float=data.opening_float, opened_by=user.id,
                    notes=data.notes)
    db.add(s); db.flush()
    audit(db, user.id, "cash_session_opened", "cash_session", s.id,
          {"opening_float": str(data.opening_float)})
    db.commit(); db.refresh(s)
    return session_out(db, s)


@router.post("/api/cash/sessions/{sid}/movements", status_code=201)
def add_movement(sid: int, data: CashMovementIn, db: Session = Depends(get_db),
                 user=Depends(require_perm("cash.movement"))):
    s = db.get(CashSession, sid)
    if not s:
        raise HTTPException(404, "Cash session not found")
    if s.status != "OPEN":
        raise HTTPException(409, "Cash session is closed")
    if data.movement_type not in ("IN", "OUT", "EXPENSE", "WITHDRAWAL"):
        raise HTTPException(422, "Invalid movement_type")
    m = CashMovement(session_id=s.id, movement_type=data.movement_type,
                     amount=data.amount, reason=data.reason, created_by=user.id)
    db.add(m); db.flush()
    audit(db, user.id, "cash_movement", "cash_session", s.id,
          {"type": data.movement_type, "amount": str(data.amount),
           "reason": data.reason})
    db.commit(); db.refresh(s)
    return session_out(db, s)


@router.post("/api/cash/sessions/{sid}/close")
def close_session(sid: int, data: CashCloseIn, db: Session = Depends(get_db),
                  user=Depends(require_perm("cash.close"))):
    s = db.get(CashSession, sid)
    if not s:
        raise HTTPException(404, "Cash session not found")
    if s.status != "OPEN":
        raise HTTPException(409, "Cash session already closed")
    f = session_figures(db, s)
    s.expected_cash = f["expected_cash"]
    s.counted_cash = data.counted_cash
    s.variance = (Decimal(str(data.counted_cash)) - f["expected_cash"]).quantize(Decimal("0.01"))
    s.status = "CLOSED"; s.closed_by = user.id
    s.closed_at = datetime.now(timezone.utc)
    if data.notes:
        s.notes = data.notes
    audit(db, user.id, "cash_session_closed", "cash_session", s.id,
          {"expected": str(s.expected_cash), "counted": str(s.counted_cash),
           "variance": str(s.variance)})
    db.commit(); db.refresh(s)
    return session_out(db, s)


@router.get("/api/cash/sessions/{sid}/z-report")
def z_report(sid: int, db: Session = Depends(get_db),
             user=Depends(require_perm("cash.view"))):
    s = db.get(CashSession, sid)
    if not s:
        raise HTTPException(404, "Cash session not found")
    f = session_figures(db, s)
    out = session_out(db, s)
    out.update({"payments_by_method": {"CASH": money(f["cash_sales"]),
                                       "CARD": money(f["card_sales"]),
                                       "MIXED": money(f["mixed_sales"])},
                "orders_count": f["orders_count"],
                "payments_count": f["payments_count"],
                "refunds_total": money(f["refunds"])})
    return out


# ---------------- Customers & loyalty ----------------
def _customer_stats(db, c):
    orders = db.query(Order).filter_by(customer_id=c.id).all()
    total = sum((Decimal(str(o.total)) for o in orders
                 if o.status != "CANCELLED"), Decimal("0"))
    return len(orders), total


@router.get("/api/customers")
def list_customers(search: str | None = None, db: Session = Depends(get_db),
                   user=Depends(require_perm("customers.view"))):
    q = db.query(Customer).filter(Customer.deleted_at.is_(None))
    if search:
        like = f"%{search}%"
        q = q.filter((Customer.name.ilike(like)) | (Customer.phone.ilike(like)))
    return [customer_out(c, *_customer_stats(db, c))
            for c in q.order_by(Customer.name).all()]


@router.post("/api/customers", status_code=201)
def create_customer(data: CustomerIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("customers.manage"))):
    if data.phone and db.query(Customer).filter_by(phone=data.phone).first():
        raise HTTPException(409, "Phone already used by another customer")
    c = Customer(**data.model_dump())
    db.add(c); db.flush()
    audit(db, user.id, "customer_created", "customer", c.id, {"name": c.name})
    db.commit(); db.refresh(c)
    return customer_out(c, 0, Decimal("0"))


@router.get("/api/customers/{cid}")
def get_customer(cid: int, db: Session = Depends(get_db),
                 user=Depends(require_perm("customers.view"))):
    c = db.get(Customer, cid)
    if not c or c.deleted_at:
        raise HTTPException(404, "Customer not found")
    out = customer_out(c, *_customer_stats(db, c))
    orders = (db.query(Order).filter_by(customer_id=c.id)
              .order_by(Order.id.desc()).all())
    out["orders"] = [{"id": o.id, "order_number": o.order_number,
                      "status": o.status, "total": money(o.total),
                      "payment_status": o.payment_status,
                      "created_at": _iso(o.created_at)} for o in orders]
    txs = (db.query(LoyaltyTransaction).filter_by(customer_id=c.id)
           .order_by(LoyaltyTransaction.id.desc()).all())
    out["loyalty_transactions"] = [
        {"id": t.id, "points_delta": t.points_delta, "reason": t.reason,
         "order_id": t.order_id, "created_at": _iso(t.created_at)} for t in txs]
    return out


@router.put("/api/customers/{cid}")
def update_customer(cid: int, data: CustomerUpdate, db: Session = Depends(get_db),
                    user=Depends(require_perm("customers.manage"))):
    c = db.get(Customer, cid)
    if not c or c.deleted_at:
        raise HTTPException(404, "Customer not found")
    vals = data.model_dump(exclude_unset=True)
    if vals.get("phone"):
        other = db.query(Customer).filter_by(phone=vals["phone"]).first()
        if other and other.id != c.id:
            raise HTTPException(409, "Phone already used by another customer")
    for k, v in vals.items():
        setattr(c, k, v)
    audit(db, user.id, "customer_updated", "customer", c.id, vals)
    db.commit(); db.refresh(c)
    return customer_out(c, *_customer_stats(db, c))


@router.delete("/api/customers/{cid}")
def delete_customer(cid: int, db: Session = Depends(get_db),
                    user=Depends(require_perm("customers.manage"))):
    c = db.get(Customer, cid)
    if not c or c.deleted_at:
        raise HTTPException(404, "Customer not found")
    c.deleted_at = datetime.now(timezone.utc); c.is_active = False
    audit(db, user.id, "customer_deleted", "customer", c.id, {})
    db.commit()
    return {"ok": True}


@router.post("/api/customers/{cid}/loyalty")
def adjust_loyalty(cid: int, data: LoyaltyIn, db: Session = Depends(get_db),
                   user=Depends(require_perm("loyalty.adjust"))):
    c = db.get(Customer, cid)
    if not c or c.deleted_at:
        raise HTTPException(404, "Customer not found")
    if data.points_delta == 0:
        raise HTTPException(422, "points_delta cannot be 0")
    if c.loyalty_points + data.points_delta < 0:
        raise HTTPException(422, "Insufficient loyalty points")
    c.loyalty_points += data.points_delta
    db.add(LoyaltyTransaction(customer_id=c.id, points_delta=data.points_delta,
                              reason=data.reason, created_by=user.id))
    audit(db, user.id, "loyalty_adjusted", "customer", c.id,
          {"points_delta": data.points_delta, "reason": data.reason})
    db.commit(); db.refresh(c)
    return customer_out(c, *_customer_stats(db, c))


# ---------------- Delivery ----------------
@router.get("/api/delivery/zones")
def list_zones(db: Session = Depends(get_db),
               user=Depends(require_perm("delivery.view"))):
    return [zone_out(z) for z in db.query(DeliveryZone)
            .order_by(DeliveryZone.name).all()]


@router.post("/api/delivery/zones", status_code=201)
def create_zone(data: DeliveryZoneIn, db: Session = Depends(get_db),
                user=Depends(require_perm("delivery.manage"))):
    if db.query(DeliveryZone).filter_by(name=data.name).first():
        raise HTTPException(409, "Zone name already exists")
    z = DeliveryZone(**data.model_dump())
    db.add(z); db.flush()
    audit(db, user.id, "delivery_zone_created", "delivery_zone", z.id,
          {"name": z.name, "fee": str(z.fee)})
    db.commit(); db.refresh(z)
    return zone_out(z)


@router.put("/api/delivery/zones/{zid}")
def update_zone(zid: int, data: DeliveryZoneUpdate, db: Session = Depends(get_db),
                user=Depends(require_perm("delivery.manage"))):
    z = db.get(DeliveryZone, zid)
    if not z:
        raise HTTPException(404, "Zone not found")
    vals = data.model_dump(exclude_unset=True)
    if vals.get("name"):
        other = db.query(DeliveryZone).filter_by(name=vals["name"]).first()
        if other and other.id != z.id:
            raise HTTPException(409, "Zone name already exists")
    for k, v in vals.items():
        setattr(z, k, v)
    audit(db, user.id, "delivery_zone_updated", "delivery_zone", z.id,
          {k: str(v) for k, v in vals.items()})
    db.commit(); db.refresh(z)
    return zone_out(z)


@router.delete("/api/delivery/zones/{zid}")
def delete_zone(zid: int, db: Session = Depends(get_db),
                user=Depends(require_perm("delivery.manage"))):
    z = db.get(DeliveryZone, zid)
    if not z:
        raise HTTPException(404, "Zone not found")
    z.is_active = False
    audit(db, user.id, "delivery_zone_deactivated", "delivery_zone", z.id, {})
    db.commit()
    return {"ok": True}


@router.get("/api/delivery/drivers")
def list_drivers(db: Session = Depends(get_db),
                 user=Depends(require_perm("delivery.view"))):
    drivers = [u for u in db.query(User).filter_by(is_active=True).all()
               if "DELIVERY_DRIVER" in u.role_names]
    return [{"id": u.id, "full_name": u.full_name, "username": u.username}
            for u in drivers]


def _validate_driver(db, driver_id):
    u = db.get(User, driver_id)
    if not u or not u.is_active or "DELIVERY_DRIVER" not in u.role_names:
        raise HTTPException(422, "Invalid driver (needs DELIVERY_DRIVER role)")
    return u


@router.get("/api/delivery")
def list_deliveries(status: str | None = None, db: Session = Depends(get_db),
                    user=Depends(require_perm("delivery.view"))):
    q = db.query(Delivery)
    if status:
        q = q.filter_by(status=status)
    if "delivery.manage" not in user.permission_names:
        q = q.filter_by(driver_id=user.id)  # drivers only see their deliveries
    return [delivery_out(d, _user_name(db, d.driver_id))
            for d in q.order_by(Delivery.id.desc()).all()]


@router.post("/api/delivery", status_code=201)
def create_delivery(data: DeliveryIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("delivery.manage"))):
    order = db.get(Order, data.order_id)
    if not order:
        raise HTTPException(404, "Order not found")
    if order.status in ("COMPLETED", "CANCELLED"):
        raise HTTPException(409, f"Cannot deliver {order.status} order")
    if db.query(Delivery).filter_by(order_id=order.id).first():
        raise HTTPException(409, "Delivery already exists for this order")
    zone = None; fee = Decimal("0")
    if data.zone_id is not None:
        zone = db.get(DeliveryZone, data.zone_id)
        if not zone or not zone.is_active:
            raise HTTPException(422, "Invalid or inactive zone")
        fee = Decimal(str(zone.fee))
        if Decimal(str(order.subtotal)) < Decimal(str(zone.min_order)):
            raise HTTPException(422, "Order below zone minimum")
    if data.customer_id is not None:
        cust = db.get(Customer, data.customer_id)
        if not cust or cust.deleted_at:
            raise HTTPException(422, "Invalid customer_id")
        order.customer_id = cust.id
        order.customer_name = order.customer_name or cust.name
    if data.driver_id is not None:
        _validate_driver(db, data.driver_id)
    d = Delivery(order_id=order.id, customer_id=data.customer_id or order.customer_id,
                 zone_id=data.zone_id, driver_id=data.driver_id,
                 address=data.address, phone=data.phone, fee=fee,
                 status="ASSIGNED" if data.driver_id else "PENDING",
                 payment_on_delivery=data.payment_on_delivery,
                 notes=data.notes, created_by=user.id,
                 assigned_at=datetime.now(timezone.utc) if data.driver_id else None)
    db.add(d)
    order.order_type = "DELIVERY"
    order.delivery_fee = fee
    db.flush(); recalc_order(order)
    audit(db, user.id, "delivery_created", "delivery", d.id,
          {"order_id": order.id, "fee": str(fee), "driver_id": data.driver_id})
    db.commit(); db.refresh(d)
    return delivery_out(d, _user_name(db, d.driver_id))


@router.post("/api/delivery/{did}/assign")
def assign_delivery(did: int, data: DeliveryAssignIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("delivery.manage"))):
    d = db.get(Delivery, did)
    if not d:
        raise HTTPException(404, "Delivery not found")
    if d.status in ("DELIVERED", "CANCELLED"):
        raise HTTPException(409, f"Delivery is {d.status}")
    _validate_driver(db, data.driver_id)
    d.driver_id = data.driver_id
    if d.status == "PENDING":
        d.status = "ASSIGNED"
    d.assigned_at = datetime.now(timezone.utc)
    audit(db, user.id, "delivery_assigned", "delivery", d.id,
          {"driver_id": data.driver_id})
    db.commit(); db.refresh(d)
    return delivery_out(d, _user_name(db, d.driver_id))


DELIVERY_TRANSITIONS = {
    "PENDING": {"ASSIGNED", "CANCELLED"},
    "ASSIGNED": {"PICKED_UP", "CANCELLED", "FAILED"},
    "PICKED_UP": {"ON_THE_WAY", "FAILED"},
    "ON_THE_WAY": {"DELIVERED", "FAILED"},
    "FAILED": {"ASSIGNED", "CANCELLED"},
    "DELIVERED": set(), "CANCELLED": set(),
}


@router.post("/api/delivery/{did}/transition")
def delivery_transition(did: int, data: DeliveryTransitionIn,
                        db: Session = Depends(get_db),
                        user=Depends(require_any_perm("delivery.update",
                                                      "delivery.manage"))):
    d = db.get(Delivery, did)
    if not d:
        raise HTTPException(404, "Delivery not found")
    if ("delivery.manage" not in user.permission_names
            and d.driver_id != user.id):
        raise HTTPException(403, "Not your delivery")
    to = data.to_status
    if to not in DELIVERY_TRANSITIONS.get(d.status, set()):
        raise HTTPException(409, f"Invalid transition {d.status} -> {to}")
    if to == "ASSIGNED" and not d.driver_id:
        raise HTTPException(422, "Assign a driver first")
    now = datetime.now(timezone.utc)
    d.status = to
    if to == "PICKED_UP":
        d.picked_up_at = now
    if to == "DELIVERED":
        d.delivered_at = now
    audit(db, user.id, "delivery_transition", "delivery", d.id, {"to_status": to})
    db.commit(); db.refresh(d)
    return delivery_out(d, _user_name(db, d.driver_id))


# ---------------- Employees, shifts, attendance ----------------
@router.get("/api/employees")
def list_employees(db: Session = Depends(get_db),
                   user=Depends(require_perm("employees.view"))):
    return [employee_out(e) for e in db.query(Employee)
            .filter(Employee.deleted_at.is_(None))
            .order_by(Employee.full_name).all()]


def _apply_roles(db, target_user, role_names):
    roles = []
    for name in role_names:
        r = db.query(Role).filter_by(name=name).first()
        if not r:
            raise HTTPException(422, f"Unknown role {name}")
        roles.append(r)
    target_user.roles = roles


@router.post("/api/employees", status_code=201)
def create_employee(data: EmployeeIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("employees.manage"))):
    account = None
    if data.username:
        if not data.password:
            raise HTTPException(422, "password required with username")
        if "users.manage" not in user.permission_names:
            raise HTTPException(403, "Missing permission users.manage")
        if db.query(User).filter_by(username=data.username).first():
            raise HTTPException(409, "Username already exists")
        account = User(username=data.username, full_name=data.full_name,
                       password_hash=hash_password(data.password))
        db.add(account); db.flush()
        _apply_roles(db, account, data.roles)
    e = Employee(user_id=account.id if account else None,
                 full_name=data.full_name, phone=data.phone, email=data.email,
                 position=data.position, hire_date=data.hire_date,
                 base_salary=data.base_salary)
    db.add(e); db.flush()
    audit(db, user.id, "employee_created", "employee", e.id,
          {"full_name": e.full_name, "username": data.username,
           "roles": data.roles})
    db.commit(); db.refresh(e)
    return employee_out(e)


@router.put("/api/employees/{eid}")
def update_employee(eid: int, data: EmployeeUpdate, db: Session = Depends(get_db),
                    user=Depends(require_perm("employees.manage"))):
    e = db.get(Employee, eid)
    if not e or e.deleted_at:
        raise HTTPException(404, "Employee not found")
    vals = data.model_dump(exclude_unset=True)
    for k, v in vals.items():
        setattr(e, k, v)
    audit(db, user.id, "employee_updated", "employee", e.id,
          {k: str(v) for k, v in vals.items()})
    db.commit(); db.refresh(e)
    return employee_out(e)


@router.delete("/api/employees/{eid}")
def delete_employee(eid: int, db: Session = Depends(get_db),
                    user=Depends(require_perm("employees.manage"))):
    e = db.get(Employee, eid)
    if not e or e.deleted_at:
        raise HTTPException(404, "Employee not found")
    e.deleted_at = datetime.now(timezone.utc); e.is_active = False
    if e.user:
        e.user.is_active = False
    audit(db, user.id, "employee_deactivated", "employee", e.id, {})
    db.commit()
    return {"ok": True}


@router.put("/api/employees/{eid}/roles")
def set_employee_roles(eid: int, data: EmployeeRolesIn,
                       db: Session = Depends(get_db),
                       user=Depends(require_perm("users.manage"))):
    e = db.get(Employee, eid)
    if not e or e.deleted_at:
        raise HTTPException(404, "Employee not found")
    if not e.user:
        raise HTTPException(422, "Employee has no user account")
    before = e.user.role_names
    _apply_roles(db, e.user, data.roles)
    audit(db, user.id, "employee_roles_changed", "employee", e.id,
          {"before": before, "after": data.roles})
    db.commit(); db.refresh(e)
    return employee_out(e)


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


@router.get("/api/employees/shifts")
def list_shifts(employee_id: int | None = None, db: Session = Depends(get_db),
                user=Depends(require_perm("shifts.view"))):
    q = db.query(Shift)
    if employee_id:
        q = q.filter_by(employee_id=employee_id)
    return [shift_out(s) for s in q.order_by(Shift.starts_at.desc()).all()]


@router.post("/api/employees/shifts", status_code=201)
def create_shift(data: ShiftIn, db: Session = Depends(get_db),
                 user=Depends(require_perm("shifts.manage"))):
    e = db.get(Employee, data.employee_id)
    if not e or e.deleted_at or not e.is_active:
        raise HTTPException(422, "Invalid employee")
    if _aware(data.ends_at) <= _aware(data.starts_at):
        raise HTTPException(422, "ends_at must be after starts_at")
    for other in (db.query(Shift).filter_by(employee_id=e.id, status="SCHEDULED")
                  .all()):
        if (_aware(data.starts_at) < _aware(other.ends_at)
                and _aware(other.starts_at) < _aware(data.ends_at)):
            raise HTTPException(409, "Shift overlaps an existing shift")
    sh = Shift(employee_id=e.id, starts_at=data.starts_at, ends_at=data.ends_at,
               role_label=data.role_label, notes=data.notes)
    db.add(sh); db.flush()
    audit(db, user.id, "shift_created", "shift", sh.id,
          {"employee_id": e.id})
    db.commit(); db.refresh(sh)
    return shift_out(sh)


@router.post("/api/employees/shifts/{sid}/cancel")
def cancel_shift(sid: int, db: Session = Depends(get_db),
                 user=Depends(require_perm("shifts.manage"))):
    sh = db.get(Shift, sid)
    if not sh:
        raise HTTPException(404, "Shift not found")
    if sh.status == "CANCELLED":
        raise HTTPException(409, "Shift already cancelled")
    sh.status = "CANCELLED"
    audit(db, user.id, "shift_cancelled", "shift", sh.id, {})
    db.commit(); db.refresh(sh)
    return shift_out(sh)


@router.get("/api/employees/attendance")
def list_attendance(employee_id: int | None = None, db: Session = Depends(get_db),
                    user=Depends(require_perm("attendance.view"))):
    q = db.query(Attendance)
    if employee_id:
        q = q.filter_by(employee_id=employee_id)
    return [attendance_out(a) for a in
            q.order_by(Attendance.id.desc()).limit(200).all()]


@router.post("/api/employees/attendance/clock-in", status_code=201)
def clock_in(data: AttendanceIn, db: Session = Depends(get_db),
             user=Depends(require_perm("attendance.manage"))):
    e = db.get(Employee, data.employee_id)
    if not e or e.deleted_at or not e.is_active:
        raise HTTPException(422, "Invalid employee")
    open_att = (db.query(Attendance)
                .filter_by(employee_id=e.id, clock_out=None).first())
    if open_att:
        raise HTTPException(409, "Employee already clocked in")
    a = Attendance(employee_id=e.id, notes=data.notes)
    db.add(a); db.flush()
    audit(db, user.id, "attendance_clock_in", "employee", e.id, {})
    db.commit(); db.refresh(a)
    return attendance_out(a)


@router.post("/api/employees/attendance/clock-out")
def clock_out(data: AttendanceIn, db: Session = Depends(get_db),
              user=Depends(require_perm("attendance.manage"))):
    a = (db.query(Attendance).filter_by(employee_id=data.employee_id,
                                        clock_out=None)
         .order_by(Attendance.id.desc()).first())
    if not a:
        raise HTTPException(409, "Employee is not clocked in")
    a.clock_out = datetime.now(timezone.utc)
    if data.notes:
        a.notes = data.notes
    audit(db, user.id, "attendance_clock_out", "employee", a.employee_id, {})
    db.commit(); db.refresh(a)
    return attendance_out(a)
