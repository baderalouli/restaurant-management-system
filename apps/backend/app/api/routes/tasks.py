"""Waiter task system: per-waiter work queue, unassigned pool, manager
overview, claim/assign, QR confirmation, serving, table assignment and
reservation seating.

Isolation: a waiter only ever sees their own tables/orders/reservations
plus the unassigned pool (QR orders awaiting confirmation and READY
orders with no waiter), and can only act on their own orders (403 on
another waiter's). tasks.manage (manager/owner/admin) sees and can
reassign everything.
"""
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import require_any_perm, require_perm
from app.database.session import get_db
from app.models import Order, Reservation, RestaurantTable, Role, User
from app.schemas import (TableAssignIn, TaskAssignIn, order_out,
                         reservation_out, table_out)
from app.services import audit
from app.services.notifications import notify_task_assigned
from app.services.realtime import queue_event

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

# Orders a waiter is actively working (READY is reported separately in
# ready_to_serve; a QR DRAFT appears in both qr_to_confirm and here).
ACTIVE_STATUSES = ("DRAFT", "CONFIRMED", "SENT_TO_KITCHEN", "PREPARING",
                   "SERVED")
TERMINAL_STATUSES = ("COMPLETED", "CANCELLED")


# ---------- serialization ----------
def _user_out(u):
    return {"id": u.id, "username": u.username,
            "full_name": u.full_name or u.username}


def _order_out(db, o, users=None):
    out = order_out(o)  # already carries waiter_id / table_id / source
    table = db.get(RestaurantTable, o.table_id) if o.table_id else None
    out["table_name"] = table.name if table else o.table_number
    waiter = None
    if o.waiter_id:
        waiter = (users or {}).get(o.waiter_id) or db.get(User, o.waiter_id)
    out["waiter_name"] = (waiter.full_name or waiter.username) if waiter else None
    out["waiter_username"] = waiter.username if waiter else None
    return out


def _active_order(db, table_id):
    return (db.query(Order)
            .filter(Order.table_id == table_id,
                    Order.status.notin_(TERMINAL_STATUSES))
            .order_by(Order.id.desc()).first())


def _table_out(db, t, users=None):
    active = _active_order(db, t.id)
    out = table_out(t, active.id if active else None)
    out["active_order"] = _order_out(db, active, users) if active else None
    waiter = None
    if t.waiter_id:
        waiter = (users or {}).get(t.waiter_id) or db.get(User, t.waiter_id)
    out["waiter_name"] = (waiter.full_name or waiter.username) if waiter else None
    out["waiter_username"] = waiter.username if waiter else None
    return out


def _reservation_out(db, r, users=None):
    out = reservation_out(r)  # carries table_id / table_name
    waiter_id = r.table.waiter_id if r.table else None
    out["waiter_id"] = waiter_id
    waiter = None
    if waiter_id:
        waiter = (users or {}).get(waiter_id) or db.get(User, waiter_id)
    out["waiter_name"] = (waiter.full_name or waiter.username) if waiter else None
    return out


def _counts(bundle):
    return {
        "tables": len(bundle["tables"]),
        "qr_to_confirm": len(bundle["qr_to_confirm"]),
        "ready_to_serve": len(bundle["ready_to_serve"]),
        "active_orders": len(bundle["active_orders"]),
        "reservations_to_seat": len(bundle["reservations_to_seat"]),
        # Actionable right now: confirm + serve + seat.
        "total_tasks": (len(bundle["qr_to_confirm"])
                        + len(bundle["ready_to_serve"])
                        + len(bundle["reservations_to_seat"])),
    }


def _is_today(dt):
    """Reservation day in UTC (stored datetimes are UTC; SQLite drops tz)."""
    if dt is None:
        return False
    aware = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(timezone.utc).date() == \
        datetime.now(timezone.utc).date()


def _waiter_bundle(db, waiter, users=None):
    tables = (db.query(RestaurantTable)
              .filter(RestaurantTable.waiter_id == waiter.id,
                      RestaurantTable.deleted_at.is_(None))
              .order_by(RestaurantTable.area_id, RestaurantTable.pos_y,
                        RestaurantTable.pos_x, RestaurantTable.id).all())
    table_ids = [t.id for t in tables]
    own = (db.query(Order).filter(Order.waiter_id == waiter.id)
           .order_by(Order.id).all())
    qr_to_confirm = [o for o in own
                     if o.source == "QR" and o.status == "DRAFT"]
    ready = [o for o in own if o.status == "READY"]
    active = [o for o in own if o.status in ACTIVE_STATUSES]
    reservations = []
    if table_ids:
        reservations = [r for r in db.query(Reservation).filter(
            Reservation.table_id.in_(table_ids),
            Reservation.status.in_(("PENDING", "CONFIRMED")))
            .order_by(Reservation.starts_at).all() if _is_today(r.starts_at)]
    bundle = {
        "waiter": _user_out(waiter),
        "tables": [_table_out(db, t, users) for t in tables],
        "qr_to_confirm": [_order_out(db, o, users) for o in qr_to_confirm],
        "ready_to_serve": [_order_out(db, o, users) for o in ready],
        "active_orders": [_order_out(db, o, users) for o in active],
        "reservations_to_seat": [_reservation_out(db, r, users)
                                 for r in reservations],
    }
    bundle["counts"] = _counts(bundle)
    return bundle


def _unassigned_pool(db, users=None):
    """QR orders awaiting confirmation + READY orders, both waiterless."""
    rows = (db.query(Order).filter(Order.waiter_id.is_(None))
            .order_by(Order.id).all())
    pool = [o for o in rows
            if (o.source == "QR" and o.status == "DRAFT")
            or o.status == "READY"]
    return [_order_out(db, o, users) for o in pool]


def _pool_counts(pool):
    return {
        "unassigned_pool": len(pool),
        "unassigned_qr_to_confirm": sum(
            1 for o in pool if o["source"] == "QR" and o["status"] == "DRAFT"),
        "unassigned_ready_to_serve": sum(
            1 for o in pool if o["status"] == "READY"),
    }


def _users_by_id(db):
    return {u.id: u for u in db.query(User).all()}


def _get_order(db, oid):
    o = db.get(Order, oid)
    if not o:
        raise HTTPException(404, "Order not found")
    return o


def _can_manage(user):
    return "tasks.manage" in user.permission_names


def _check_own_or_manage(user, order):
    if not _can_manage(user) and order.waiter_id != user.id:
        raise HTTPException(403, "Order is assigned to another waiter")


def _validate_waiter(db, waiter_id):
    waiter = db.get(User, waiter_id) if waiter_id is not None else None
    if waiter is None or "WAITER" not in waiter.role_names \
            or not waiter.is_active:
        raise HTTPException(422, "Invalid waiter_id: not an active WAITER user")
    return waiter


def _order_event(db, type_, order, **extra):
    queue_event(db, type_, entity_type="order", entity_id=order.id,
                payload={"order_number": order.order_number,
                         "status": order.status, "source": order.source,
                         "table_id": order.table_id,
                         "table_number": order.table_number,
                         "waiter_id": order.waiter_id, **extra})


# ---------- read: my queue / manager overview ----------
@router.get("/me")
def my_tasks(db: Session = Depends(get_db),
             user=Depends(require_perm("tasks.view"))):
    users = _users_by_id(db)
    bundle = _waiter_bundle(db, user, users)
    pool = _unassigned_pool(db, users)
    bundle["unassigned_pool"] = pool
    bundle["counts"].update(_pool_counts(pool))
    return bundle


@router.get("")
def all_tasks(db: Session = Depends(get_db),
              user=Depends(require_perm("tasks.manage"))):
    users = _users_by_id(db)
    waiters = (db.query(User).join(User.roles)
               .filter(Role.name == "WAITER", User.is_active.is_(True))
               .order_by(User.id).all())
    # join may duplicate multi-role users; keep first occurrence.
    seen, unique = set(), []
    for w in waiters:
        if w.id not in seen:
            seen.add(w.id)
            unique.append(w)
    bundles = [_waiter_bundle(db, w, users) for w in unique]
    pool = _unassigned_pool(db, users)
    unassigned_tables = [_table_out(db, t, users) for t in
                         db.query(RestaurantTable).filter(
                             RestaurantTable.waiter_id.is_(None),
                             RestaurantTable.deleted_at.is_(None))
                         .order_by(RestaurantTable.id).all()]
    counts = {"waiters": len(bundles),
              "unassigned_tables": len(unassigned_tables)}
    for key in ("tables", "qr_to_confirm", "ready_to_serve",
                "active_orders", "reservations_to_seat", "total_tasks"):
        counts[key] = sum(b["counts"][key] for b in bundles)
    counts.update(_pool_counts(pool))
    return {"waiters": bundles, "unassigned_pool": pool,
            "unassigned_tables": unassigned_tables, "counts": counts}


# ---------- claim / assign orders ----------
@router.post("/orders/{oid}/claim")
def claim_order(oid: int, db: Session = Depends(get_db),
                user=Depends(require_any_perm("tasks.claim", "tasks.manage"))):
    order = _get_order(db, oid)
    if order.waiter_id == user.id:
        return _order_out(db, order)  # idempotent re-claim
    if order.waiter_id is not None:
        raise HTTPException(409, "Order already assigned to another waiter")
    if order.status in TERMINAL_STATUSES:
        raise HTTPException(409, f"Order is {order.status}")
    order.waiter_id = user.id
    audit(db, user.id, "order_claimed", "order", order.id,
          {"waiter_id": user.id, "status": order.status,
           "source": order.source})
    _order_event(db, "order.updated", order, action="claimed")
    db.commit()
    db.refresh(order)
    return _order_out(db, order)


@router.post("/orders/{oid}/assign")
def assign_order(oid: int, data: TaskAssignIn,
                 db: Session = Depends(get_db),
                 user=Depends(require_perm("tasks.manage"))):
    order = _get_order(db, oid)
    waiter = _validate_waiter(db, data.waiter_id)
    if order.status in TERMINAL_STATUSES:
        raise HTTPException(409, f"Order is {order.status}")
    previous = order.waiter_id
    if previous != waiter.id:
        order.waiter_id = waiter.id
        audit(db, user.id, "order_assigned", "order", order.id,
              {"from_waiter_id": previous, "to_waiter_id": waiter.id})
        _order_event(db, "order.updated", order, action="assigned")
        where = f"Table {order.table_number}" if order.table_number \
            else "À emporter"
        notify_task_assigned(
            db, waiter.id,
            title=f"Commande assignée — {where}",
            message=f"Commande {order.order_number} ({order.status}) "
                    f"vous a été assignée.",
            order_id=order.id, entity_type="order", entity_id=order.id)
        db.commit()
        db.refresh(order)
    return _order_out(db, order)


# ---------- confirm QR / serve ----------
@router.post("/orders/{oid}/confirm-qr")
def confirm_qr_order(oid: int, db: Session = Depends(get_db),
                     user=Depends(require_any_perm("tasks.claim",
                                                   "tasks.manage"))):
    """Staff confirmation of a QR order: DRAFT -> CONFIRMED ->
    SENT_TO_KITCHEN in one action (both transitions audited)."""
    order = _get_order(db, oid)
    _check_own_or_manage(user, order)
    if order.source != "QR" or order.status != "DRAFT":
        raise HTTPException(
            409, f"Only a QR DRAFT order can be confirmed "
                 f"(source={order.source}, status={order.status})")
    for to_status in ("CONFIRMED", "SENT_TO_KITCHEN"):
        order.status = to_status
        audit(db, user.id, "order_transition", "order", order.id,
              {"to_status": to_status, "via": "tasks_confirm_qr"})
    _order_event(db, "order.status_changed", order, action="qr_confirmed")
    db.commit()
    db.refresh(order)
    return _order_out(db, order)


@router.post("/orders/{oid}/serve")
def serve_order(oid: int, db: Session = Depends(get_db),
                user=Depends(require_any_perm("tasks.claim", "tasks.manage"))):
    order = _get_order(db, oid)
    _check_own_or_manage(user, order)
    if order.status != "READY":
        raise HTTPException(409, f"Only a READY order can be served "
                                 f"(status={order.status})")
    order.status = "SERVED"
    audit(db, user.id, "order_transition", "order", order.id,
          {"to_status": "SERVED", "via": "tasks_serve"})
    _order_event(db, "order.status_changed", order, action="served")
    db.commit()
    db.refresh(order)
    return _order_out(db, order)


# ---------- assign tables ----------
@router.post("/tables/{tid}/assign")
def assign_table(tid: int, data: TableAssignIn,
                 db: Session = Depends(get_db),
                 user=Depends(require_perm("tasks.manage"))):
    table = db.get(RestaurantTable, tid)
    if not table or table.deleted_at:
        raise HTTPException(404, "Table not found")
    waiter = _validate_waiter(db, data.waiter_id) \
        if data.waiter_id is not None else None
    previous = table.waiter_id
    table.waiter_id = waiter.id if waiter else None
    # Active (non-terminal) orders on the table follow the new waiter.
    active = (db.query(Order)
              .filter(Order.table_id == table.id,
                      Order.status.notin_(TERMINAL_STATUSES)).all())
    for order in active:
        order.waiter_id = table.waiter_id
    audit(db, user.id, "table_waiter_assigned", "restaurant_table", table.id,
          {"from_waiter_id": previous, "to_waiter_id": table.waiter_id,
           "orders_updated": [o.id for o in active]})
    queue_event(db, "table.changed", entity_type="restaurant_table",
                entity_id=table.id,
                payload={"status": table.status, "name": table.name,
                         "waiter_id": table.waiter_id,
                         "action": "waiter_assigned"})
    for order in active:
        _order_event(db, "order.updated", order, action="waiter_reassigned")
    if waiter is not None and previous != waiter.id:
        notify_task_assigned(
            db, waiter.id,
            title=f"Table assignée — {table.name}",
            message=f"La table {table.name} vous a été assignée"
                    + (f" ({len(active)} commande(s) en cours)."
                       if active else "."),
            entity_type="restaurant_table", entity_id=table.id)
    db.commit()
    db.refresh(table)
    out = _table_out(db, table)
    out["orders_updated"] = len(active)
    out["updated_order_ids"] = [o.id for o in active]
    return out


# ---------- seat reservation ----------
@router.post("/reservations/{rid}/seat")
def seat_reservation(rid: int, db: Session = Depends(get_db),
                     user=Depends(require_any_perm("tasks.claim",
                                                   "tasks.manage"))):
    """Seat a reservation on my table (or any table with tasks.manage):
    creates the DRAFT order, waiter = table waiter or self. A PENDING
    reservation is confirmed then seated in one action (both audited),
    mirroring confirm-qr; other statuses are 409."""
    reservation = db.get(Reservation, rid)
    if not reservation:
        raise HTTPException(404, "Reservation not found")
    table = db.get(RestaurantTable, reservation.table_id) \
        if reservation.table_id else None
    if table is not None and not _can_manage(user) \
            and table.waiter_id not in (None, user.id):
        raise HTTPException(403, "Reservation table is assigned to "
                                 "another waiter")
    if reservation.status not in ("PENDING", "CONFIRMED"):
        raise HTTPException(409, f"Reservation {reservation.status} "
                                 f"cannot be seated")
    if table is None or table.deleted_at:
        raise HTTPException(422, "Assign a table before seating")
    if _active_order(db, table.id):
        raise HTTPException(409, "Table already has an active order")
    if reservation.status == "PENDING":
        reservation.status = "CONFIRMED"
        audit(db, user.id, "reservation_transition", "reservation",
              reservation.id, {"to_status": "CONFIRMED",
                               "via": "tasks_seat"})
    today = datetime.now(timezone.utc).strftime("%Y%m%d")
    count = db.query(Order).filter(
        Order.order_number.like(f"CMD-{today}-%")).count()
    order = Order(order_number=f"CMD-{today}-{count + 1:04d}",
                  order_type="DINE_IN", table_id=table.id,
                  table_number=table.name,
                  waiter_id=table.waiter_id or user.id,
                  customer_name=reservation.customer_name, status="DRAFT",
                  source="RESERVATION",
                  subtotal=Decimal("0"), tax_total=Decimal("0"),
                  discount_total=Decimal("0"), total=Decimal("0"),
                  created_by=user.id)
    db.add(order)
    db.flush()
    reservation.order_id = order.id
    reservation.status = "SEATED"
    table.status = "OCCUPIED"
    audit(db, user.id, "reservation_transition", "reservation",
          reservation.id, {"to_status": "SEATED", "via": "tasks_seat",
                           "order_id": order.id})
    queue_event(db, "reservation.changed", entity_type="reservation",
                entity_id=reservation.id,
                payload={"status": reservation.status,
                         "order_id": order.id})
    _order_event(db, "order.created", order, action="reservation_seated")
    db.commit()
    db.refresh(reservation)
    db.refresh(order)
    out = _reservation_out(db, reservation)
    out["order"] = _order_out(db, order)
    return out
