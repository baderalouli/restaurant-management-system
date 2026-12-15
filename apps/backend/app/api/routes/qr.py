"""QR-code ordering: admin token management, public menu/order, tracking,
staff notifications. Public endpoints are unauthenticated but token-bound,
rate-limited, and never trust client prices."""
import hashlib
import secrets
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import (Category, Product, RestaurantTable, TableQrToken, Order,
                        StaffNotification)
from app.schemas import (QrSettingsIn, QrRegenerateIn, PublicOrderIn, money)
from app.core.deps import require_perm
from app.core.config import settings as app_settings
from app.services import audit
from app.services.qr import (issue_token, resolve_token, get_settings,
                             set_settings, rate_limited, token_hash)
from app.services.orders import create_order_record

router = APIRouter(prefix="/api", tags=["qr"])


def _menu_url(db, token):
    base = get_settings(db)["qr_public_base_url"].rstrip("/")
    return f"{base}/#/menu/{token}" if base else f"/#/menu/{token}"


def _token_status(row):
    if row is None:
        return {"has_token": False, "is_active": False, "expires_at": None,
                "created_at": None, "last_used_at": None}
    return {"has_token": True, "is_active": row.is_active,
            "expires_at": row.expires_at.isoformat() if row.expires_at else None,
            "created_at": row.created_at.isoformat() if row.created_at else None,
            "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None}


# ---------- Admin: settings ----------
@router.get("/qr/settings")
def read_settings(db: Session = Depends(get_db),
                  user=Depends(require_perm("qr.view"))):
    return get_settings(db)


@router.put("/qr/settings")
def update_settings(data: QrSettingsIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("qr.manage"))):
    values = data.model_dump(exclude_unset=True)
    result = set_settings(db, values)
    audit(db, user.id, "qr_settings_updated", "settings", None, values)
    db.commit()
    return result


# ---------- Admin: tokens ----------
@router.get("/qr/tables")
def list_qr_tables(db: Session = Depends(get_db),
                   user=Depends(require_perm("qr.view"))):
    tables = (db.query(RestaurantTable)
              .filter(RestaurantTable.deleted_at.is_(None))
              .order_by(RestaurantTable.id).all())
    out = []
    for t in tables:
        row = (db.query(TableQrToken)
               .filter_by(table_id=t.id, kind="TABLE")
               .order_by(TableQrToken.id.desc()).first())
        out.append({"table_id": t.id, "table_name": t.name,
                    "area_name": t.area.name if t.area else None,
                    "table_status": t.status, **_token_status(row)})
    takeaway = (db.query(TableQrToken).filter_by(kind="TAKEAWAY")
                .order_by(TableQrToken.id.desc()).first())
    return {"tables": out, "takeaway": _token_status(takeaway),
            "settings": get_settings(db)}


@router.post("/qr/tables/{table_id}/regenerate")
def regenerate_table_token(table_id: int, data: QrRegenerateIn,
                           db: Session = Depends(get_db),
                           user=Depends(require_perm("qr.manage"))):
    table = db.get(RestaurantTable, table_id)
    if not table or table.deleted_at:
        raise HTTPException(404, "Table not found")
    plaintext, row = issue_token(db, table.id, "TABLE", user_id=user.id,
                                 expires_in_days=data.expires_in_days)
    audit(db, user.id, "qr_token_regenerated", "restaurant_table", table.id, {})
    db.commit()
    return {"table_id": table.id, "table_name": table.name, "token": plaintext,
            "menu_url": _menu_url(db, plaintext),
            "expires_at": row.expires_at.isoformat() if row.expires_at else None}


@router.post("/qr/tables/{table_id}/deactivate")
def deactivate_table_token(table_id: int, db: Session = Depends(get_db),
                           user=Depends(require_perm("qr.manage"))):
    rows = (db.query(TableQrToken)
            .filter_by(table_id=table_id, kind="TABLE", is_active=True).all())
    for row in rows:
        row.is_active = False
    audit(db, user.id, "qr_token_deactivated", "restaurant_table", table_id, {})
    db.commit()
    return {"ok": True, "deactivated": len(rows)}


@router.post("/qr/takeaway/regenerate")
def regenerate_takeaway_token(data: QrRegenerateIn, db: Session = Depends(get_db),
                              user=Depends(require_perm("qr.manage"))):
    plaintext, row = issue_token(db, None, "TAKEAWAY", user_id=user.id,
                                 expires_in_days=data.expires_in_days)
    audit(db, user.id, "qr_token_regenerated", "qr_takeaway", None, {})
    db.commit()
    return {"kind": "TAKEAWAY", "token": plaintext,
            "menu_url": _menu_url(db, plaintext),
            "expires_at": row.expires_at.isoformat() if row.expires_at else None}


@router.post("/qr/takeaway/deactivate")
def deactivate_takeaway_token(db: Session = Depends(get_db),
                              user=Depends(require_perm("qr.manage"))):
    rows = (db.query(TableQrToken)
            .filter_by(kind="TAKEAWAY", is_active=True).all())
    for row in rows:
        row.is_active = False
    audit(db, user.id, "qr_token_deactivated", "qr_takeaway", None, {})
    db.commit()
    return {"ok": True, "deactivated": len(rows)}


# ---------- Staff notifications ----------
@router.get("/notifications")
def list_notifications(unread_only: bool = False, limit: int = 50,
                       db: Session = Depends(get_db),
                       user=Depends(require_perm("orders.view"))):
    q = db.query(StaffNotification)
    if unread_only:
        q = q.filter(StaffNotification.is_read.is_(False))
    rows = q.order_by(StaffNotification.id.desc()).limit(min(limit, 200)).all()
    unread = (db.query(StaffNotification)
              .filter(StaffNotification.is_read.is_(False)).count())
    return {"unread_count": unread, "items": [
        {"id": n.id, "type": n.type, "title": n.title, "message": n.message,
         "order_id": n.order_id, "is_read": n.is_read,
         "created_at": n.created_at.isoformat() if n.created_at else None}
        for n in rows]}


@router.post("/notifications/{nid}/read")
def mark_notification_read(nid: int, db: Session = Depends(get_db),
                           user=Depends(require_perm("orders.view"))):
    n = db.get(StaffNotification, nid)
    if not n:
        raise HTTPException(404, "Notification not found")
    n.is_read = True
    db.commit()
    return {"ok": True}


@router.post("/notifications/read-all")
def mark_all_notifications_read(db: Session = Depends(get_db),
                                user=Depends(require_perm("orders.view"))):
    (db.query(StaffNotification).filter(StaffNotification.is_read.is_(False))
     .update({"is_read": True}))
    db.commit()
    return {"ok": True}


# ---------- Public: menu / order / tracking ----------
def _public_context(db, token, request=None):
    cfg = get_settings(db)
    if not cfg["qr_ordering_enabled"]:
        raise HTTPException(403, "QR ordering is disabled")
    row = resolve_token(db, token)
    if row is None:
        raise HTTPException(404, "Invalid or expired QR code")
    if row.kind == "TAKEAWAY" and not cfg["qr_takeaway_enabled"]:
        raise HTTPException(403, "Takeaway QR ordering is disabled")
    table = None
    if row.kind == "TABLE":
        table = db.get(RestaurantTable, row.table_id)
        if table is None or table.deleted_at:
            raise HTTPException(404, "Table not found")
        if table.status == "OUT_OF_SERVICE":
            raise HTTPException(409, "This table is out of service")
    return cfg, row, table


@router.get("/public/menu")
def public_menu(token: str, request: Request, db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if rate_limited(f"menu:{ip}:{token_hash(token)[:16]}", limit=60):
        raise HTTPException(429, "Too many requests")
    cfg, row, table = _public_context(db, token)
    categories = []
    for cat in db.query(Category).order_by(Category.id).all():
        products = (db.query(Product)
                    .filter(Product.category_id == cat.id,
                            Product.deleted_at.is_(None),
                            Product.is_available.is_(True))
                    .order_by(Product.id).all())
        if products:
            categories.append({"id": cat.id, "name": cat.name, "products": [
                {"id": p.id, "name": p.name, "description": p.description,
                 "price": money(p.price), "tax_rate": money(p.tax_rate)}
                for p in products]})
    return {"restaurant_name": app_settings.RESTAURANT_NAME,
            "currency": app_settings.CURRENCY, "kind": row.kind,
            "table_name": table.name if table else None,
            "requires_staff_confirmation": cfg["qr_requires_staff_confirmation"],
            "categories": categories}


@router.post("/public/orders", status_code=201)
def public_create_order(data: PublicOrderIn, request: Request,
                        db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if rate_limited(f"order:{ip}", limit=30):
        raise HTTPException(429, "Too many requests")
    cfg, row, table = _public_context(db, data.token)
    if not data.items or len(data.items) > 50:
        raise HTTPException(422, "items must contain 1 to 50 lines")
    # Idempotency: same key returns the original order, never a duplicate.
    existing = (db.query(Order)
                .filter_by(idempotency_key=data.idempotency_key).first())
    if existing is not None:
        return _public_order_out(existing, duplicate=True)
    tracking_plain = secrets.token_urlsafe(24)
    initial_status = "DRAFT" if cfg["qr_requires_staff_confirmation"] \
        else "SENT_TO_KITCHEN"
    try:
        order = create_order_record(
            db, order_type="DINE_IN" if table else "TAKEAWAY",
            items=data.items, user_id=None, table=table,
            customer_name=data.customer_name, source="QR",
            idempotency_key=data.idempotency_key,
            tracking_token_hash=hashlib.sha256(tracking_plain.encode()).hexdigest(),
            initial_status=initial_status, max_quantity_per_item=50)
    except HTTPException:
        db.rollback()
        raise
    if data.note:
        audit(db, None, "qr_order_note", "order", order.id, {"note": data.note})
    row.last_used_at = datetime.now(timezone.utc)
    where = f"Table {table.name}" if table else "À emporter (QR)"
    db.add(StaffNotification(
        type="QR_ORDER", title=f"Nouvelle commande QR — {where}",
        message=(f"Commande {order.order_number} · {money(order.total)} MAD"
                 + (" · en attente de confirmation" if initial_status == "DRAFT"
                    else " · envoyée en cuisine")),
        order_id=order.id))
    try:
        db.commit()
    except IntegrityError:
        # Concurrent duplicate submission lost the race: return the winner.
        db.rollback()
        existing = (db.query(Order)
                    .filter_by(idempotency_key=data.idempotency_key).first())
        if existing is not None:
            return _public_order_out(existing, duplicate=True)
        raise HTTPException(409, "Duplicate submission")
    db.refresh(order)
    out = _public_order_out(order, duplicate=False)
    out["tracking_token"] = tracking_plain
    return out


def _public_order_out(order, duplicate=False):
    return {"order_number": order.order_number, "status": order.status,
            "order_type": order.order_type, "table_name": order.table_number,
            "subtotal": money(order.subtotal), "tax_total": money(order.tax_total),
            "total": money(order.total), "duplicate": duplicate,
            "items": [{"product_name": i.product_name, "quantity": i.quantity,
                       "unit_price": money(i.unit_price),
                       "line_total": money(i.line_total), "note": i.note}
                      for i in order.items]}


@router.get("/public/orders/{tracking_token}")
def public_order_status(tracking_token: str, request: Request,
                        db: Session = Depends(get_db)):
    ip = request.client.host if request.client else "unknown"
    if rate_limited(f"track:{ip}", limit=60):
        raise HTTPException(429, "Too many requests")
    digest = hashlib.sha256(tracking_token.encode()).hexdigest()
    order = db.query(Order).filter_by(tracking_token_hash=digest).first()
    if order is None:
        raise HTTPException(404, "Order not found")
    return _public_order_out(order)
