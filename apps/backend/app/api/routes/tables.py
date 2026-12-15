from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import DiningArea, RestaurantTable, Reservation, Order, User
from app.schemas import (AreaIn, TableIn, TableUpdate, TableStatusIn, ReservationIn,
    ReservationUpdate, area_out, table_out, reservation_out, order_out)
from app.core.deps import require_perm, require_any_perm
from app.services import audit, refresh_table_status
from app.services.realtime import queue_event

router = APIRouter(prefix="/api", tags=["tables"])
TABLE_STATUSES = {"FREE", "OCCUPIED", "RESERVED", "BILL_REQUESTED", "OUT_OF_SERVICE"}
ACTIVE_RES = ("PENDING", "CONFIRMED", "SEATED")
RES_TRANSITIONS = {"PENDING": {"CONFIRMED", "CANCELLED", "NO_SHOW"},
                   "CONFIRMED": {"SEATED", "CANCELLED", "NO_SHOW"},
                   "SEATED": set(), "CANCELLED": set(), "NO_SHOW": set()}

def _active_order_id(db, table_id):
    o = (db.query(Order).filter(Order.table_id == table_id,
         Order.status.notin_(["COMPLETED", "CANCELLED"])).order_by(Order.id.desc()).first())
    return o.id if o else None

def _get_table(db, tid):
    t = db.get(RestaurantTable, tid)
    if not t or t.deleted_at: raise HTTPException(404, "Table not found")
    return t

def _check_waiter(db, waiter_id):
    if waiter_id is not None and not db.get(User, waiter_id):
        raise HTTPException(422, "Invalid waiter_id")

# --- Staff (for waiter assignment pickers) ---
@router.get("/staff")
def list_staff(db: Session = Depends(get_db), user=Depends(require_perm("tables.view"))):
    return [{"id": u.id, "full_name": u.full_name or u.username, "roles": u.role_names}
            for u in db.query(User).filter(User.is_active.is_(True)).order_by(User.id).all()]

# --- Dining areas ---
@router.get("/areas")
def list_areas(db: Session = Depends(get_db), user=Depends(require_perm("tables.view"))):
    return [area_out(a) for a in db.query(DiningArea).filter(DiningArea.is_active.is_(True))
            .order_by(DiningArea.sort_order, DiningArea.id).all()]

@router.post("/areas", status_code=201)
def create_area(data: AreaIn, db: Session = Depends(get_db), user=Depends(require_perm("tables.manage"))):
    if db.query(DiningArea).filter_by(name=data.name).first():
        raise HTTPException(409, "Area exists")
    a = DiningArea(name=data.name, sort_order=data.sort_order); db.add(a); db.flush()
    audit(db, user.id, "area_created", "dining_area", a.id, {"name": a.name})
    db.commit(); db.refresh(a); return area_out(a)

@router.delete("/areas/{aid}")
def delete_area(aid: int, db: Session = Depends(get_db), user=Depends(require_perm("tables.manage"))):
    a = db.get(DiningArea, aid)
    if not a or not a.is_active: raise HTTPException(404, "Area not found")
    if db.query(RestaurantTable).filter(RestaurantTable.area_id == aid,
            RestaurantTable.deleted_at.is_(None)).count():
        raise HTTPException(409, "Area still has tables")
    a.is_active = False
    audit(db, user.id, "area_deleted", "dining_area", a.id, {})
    db.commit(); return {"ok": True}

# --- Tables / floor plan ---
@router.get("/tables")
def list_tables(area_id: int | None = None, status: str | None = None,
                db: Session = Depends(get_db), user=Depends(require_perm("tables.view"))):
    q = db.query(RestaurantTable).filter(RestaurantTable.deleted_at.is_(None))
    if area_id: q = q.filter(RestaurantTable.area_id == area_id)
    if status: q = q.filter(RestaurantTable.status == status)
    return [table_out(t, _active_order_id(db, t.id))
            for t in q.order_by(RestaurantTable.area_id, RestaurantTable.pos_y,
                                RestaurantTable.pos_x, RestaurantTable.id).all()]

@router.post("/tables", status_code=201)
def create_table(data: TableIn, db: Session = Depends(get_db), user=Depends(require_perm("tables.manage"))):
    if not db.get(DiningArea, data.area_id): raise HTTPException(422, "Invalid area_id")
    _check_waiter(db, data.waiter_id)
    if db.query(RestaurantTable).filter(RestaurantTable.area_id == data.area_id,
            RestaurantTable.name == data.name, RestaurantTable.deleted_at.is_(None)).first():
        raise HTTPException(409, "Table name already exists in this area")
    t = RestaurantTable(**data.model_dump()); db.add(t); db.flush()
    audit(db, user.id, "table_created", "restaurant_table", t.id, {"name": t.name})
    queue_event(db, "table.changed", entity_type="restaurant_table", entity_id=t.id, payload={"status": t.status, "name": t.name})
    db.commit(); db.refresh(t); return table_out(t)

@router.put("/tables/{tid}")
def update_table(tid: int, data: TableUpdate, db: Session = Depends(get_db),
                 user=Depends(require_any_perm("tables.manage", "tables.assign"))):
    t = _get_table(db, tid)
    fields = data.model_dump(exclude_unset=True)
    # Waiter assignment is allowed with tables.assign; structural edits need tables.manage.
    if set(fields) - {"waiter_id"} and "tables.manage" not in user.permission_names:
        raise HTTPException(403, "Missing permission tables.manage")
    if "area_id" in fields and not db.get(DiningArea, fields["area_id"]):
        raise HTTPException(422, "Invalid area_id")
    _check_waiter(db, fields.get("waiter_id"))
    for k, v in fields.items(): setattr(t, k, v)
    audit(db, user.id, "table_updated", "restaurant_table", t.id, {"fields": sorted(fields)})
    queue_event(db, "table.changed", entity_type="restaurant_table", entity_id=t.id, payload={"status": t.status, "name": t.name})
    db.commit(); db.refresh(t); return table_out(t, _active_order_id(db, t.id))

@router.post("/tables/{tid}/status")
def set_table_status(tid: int, data: TableStatusIn, db: Session = Depends(get_db),
                     user=Depends(require_any_perm("tables.manage", "tables.assign"))):
    t = _get_table(db, tid)
    if data.status not in TABLE_STATUSES: raise HTTPException(422, "Invalid table status")
    if data.status == "FREE" and _active_order_id(db, tid):
        raise HTTPException(409, "Table has an active order")
    if data.status == "OUT_OF_SERVICE" and "tables.manage" not in user.permission_names:
        raise HTTPException(403, "Missing permission tables.manage")
    t.status = data.status
    audit(db, user.id, "table_status_changed", "restaurant_table", t.id, {"status": data.status})
    queue_event(db, "table.changed", entity_type="restaurant_table", entity_id=t.id, payload={"status": t.status, "name": t.name})
    db.commit(); db.refresh(t); return table_out(t, _active_order_id(db, t.id))

@router.delete("/tables/{tid}")
def delete_table(tid: int, db: Session = Depends(get_db), user=Depends(require_perm("tables.manage"))):
    t = _get_table(db, tid)
    if _active_order_id(db, tid): raise HTTPException(409, "Table has an active order")
    t.deleted_at = datetime.now(timezone.utc); t.status = "OUT_OF_SERVICE"
    audit(db, user.id, "table_deleted", "restaurant_table", t.id, {})
    queue_event(db, "table.changed", entity_type="restaurant_table", entity_id=t.id, payload={"status": t.status, "deleted": True})
    db.commit(); return {"ok": True}

# --- Reservations ---
def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

def _validate_reservation(db, table_id, party_size, starts_at, ends_at, exclude_id=None):
    starts_at, ends_at = _aware(starts_at), _aware(ends_at)
    if ends_at <= starts_at: raise HTTPException(422, "ends_at must be after starts_at")
    if table_id is not None:
        t = _get_table(db, table_id)
        if party_size > t.capacity:
            raise HTTPException(422, f"Party of {party_size} exceeds table capacity {t.capacity}")
        for r in db.query(Reservation).filter(Reservation.table_id == table_id,
                Reservation.status.in_(ACTIVE_RES)).all():
            if exclude_id and r.id == exclude_id: continue
            if starts_at < _aware(r.ends_at) and _aware(r.starts_at) < ends_at:
                raise HTTPException(409, "Table already reserved for an overlapping period")
    return starts_at, ends_at

@router.get("/reservations")
def list_reservations(status: str | None = None, db: Session = Depends(get_db),
                      user=Depends(require_perm("reservations.view"))):
    q = db.query(Reservation)
    if status: q = q.filter(Reservation.status == status)
    return [reservation_out(r) for r in q.order_by(Reservation.starts_at).all()]

@router.post("/reservations", status_code=201)
def create_reservation(data: ReservationIn, db: Session = Depends(get_db),
                       user=Depends(require_perm("reservations.manage"))):
    starts_at, ends_at = _validate_reservation(db, data.table_id, data.party_size,
                                               data.starts_at, data.ends_at)
    r = Reservation(customer_name=data.customer_name, phone=data.phone, party_size=data.party_size,
                    starts_at=starts_at, ends_at=ends_at, table_id=data.table_id,
                    notes=data.notes, created_by=user.id)
    db.add(r); db.flush()
    audit(db, user.id, "reservation_created", "reservation", r.id, {"customer": r.customer_name})
    queue_event(db, "reservation.changed", entity_type="reservation", entity_id=r.id, payload={"status": r.status})
    db.commit(); db.refresh(r); return reservation_out(r)

@router.put("/reservations/{rid}")
def update_reservation(rid: int, data: ReservationUpdate, db: Session = Depends(get_db),
                       user=Depends(require_perm("reservations.manage"))):
    r = db.get(Reservation, rid)
    if not r: raise HTTPException(404, "Reservation not found")
    if r.status not in ("PENDING", "CONFIRMED"):
        raise HTTPException(409, f"Reservation {r.status} cannot be edited")
    fields = data.model_dump(exclude_unset=True)
    for k, v in fields.items(): setattr(r, k, v)
    r.starts_at, r.ends_at = _validate_reservation(db, r.table_id, r.party_size,
                                                   r.starts_at, r.ends_at, exclude_id=r.id)
    audit(db, user.id, "reservation_updated", "reservation", r.id, {"fields": sorted(fields)})
    db.commit(); db.refresh(r); return reservation_out(r)

@router.post("/reservations/{rid}/transition")
def reservation_transition(rid: int, data: TableStatusIn, db: Session = Depends(get_db),
                           user=Depends(require_perm("reservations.manage"))):
    r = db.get(Reservation, rid)
    if not r: raise HTTPException(404, "Reservation not found")
    to = data.status
    if to not in RES_TRANSITIONS.get(r.status, set()):
        raise HTTPException(409, f"Invalid transition {r.status} -> {to}")
    order = None
    if to == "SEATED":
        if not r.table_id: raise HTTPException(422, "Assign a table before seating")
        table = _get_table(db, r.table_id)
        if _active_order_id(db, table.id):
            raise HTTPException(409, "Table already has an active order")
        today = datetime.now(timezone.utc).strftime("%Y%m%d")
        count = db.query(Order).filter(Order.order_number.like(f"CMD-{today}-%")).count()
        from decimal import Decimal
        order = Order(order_number=f"CMD-{today}-{count+1:04d}", order_type="DINE_IN",
                      table_id=table.id, table_number=table.name, waiter_id=table.waiter_id,
                      customer_name=r.customer_name, status="DRAFT",
                      subtotal=Decimal("0"), tax_total=Decimal("0"),
                      discount_total=Decimal("0"), total=Decimal("0"), created_by=user.id)
        db.add(order); db.flush(); r.order_id = order.id; table.status = "OCCUPIED"
    r.status = to
    audit(db, user.id, "reservation_transition", "reservation", r.id, {"to_status": to})
    queue_event(db, "reservation.changed", entity_type="reservation", entity_id=r.id, payload={"status": r.status, "order_id": r.order_id})
    db.commit(); db.refresh(r)
    out = reservation_out(r)
    if order: out["order"] = order_out(order)
    return out
