"""Staff notifications (Milestone 6).

Notifications are role-targeted, deduplicated, read per user, and can be
muted per user/type. Generation points: QR order (existing), kitchen
order ready, low stock (crossing + daily scan), reservation reminders
(scheduler scan), backup success/failure.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from app.core.config import settings
from app.models import (Ingredient, NotificationPreference, NotificationRead,
                        Reservation, StaffNotification)
from app.services.realtime import queue_event, visible_to_roles

# Default audiences per type (SUPER_ADMIN always sees all).
TARGET_ROLES = {
    "QR_ORDER": ["OWNER", "MANAGER", "CASHIER", "WAITER", "KITCHEN"],
    "ORDER_READY": ["OWNER", "MANAGER", "CASHIER", "WAITER"],
    "LOW_STOCK": ["OWNER", "MANAGER", "INVENTORY_MANAGER"],
    "RESERVATION_REMINDER": ["OWNER", "MANAGER", "CASHIER", "WAITER"],
    "BACKUP_SUCCESS": ["OWNER", "MANAGER"],
    "BACKUP_FAILURE": ["OWNER", "MANAGER"],
    "BACKUP_RESTORED": ["OWNER", "MANAGER"],
}
NOTIFICATION_TYPES = sorted(TARGET_ROLES)


def notification_out(n, is_read=False):
    return {
        "id": n.id, "type": n.type, "title": n.title, "message": n.message,
        "order_id": n.order_id, "entity_type": n.entity_type,
        "entity_id": n.entity_id, "priority": n.priority or "NORMAL",
        "is_read": bool(is_read),
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def create_notification(db, type_, title, message="", *, order_id=None,
                        entity_type=None, entity_id=None, target_roles=None,
                        dedupe_key=None, priority="NORMAL"):
    """Create (or return the deduplicated existing) notification.

    Caller commits; the realtime event broadcasts after commit.
    Returns (notification, created_bool).
    """
    if dedupe_key:
        existing = (db.query(StaffNotification)
                    .filter_by(dedupe_key=dedupe_key).first())
        if existing is not None:
            return existing, False
    roles = list(target_roles) if target_roles is not None \
        else list(TARGET_ROLES.get(type_, []))
    n = StaffNotification(
        type=type_, title=title, message=message, order_id=order_id,
        entity_type=entity_type, entity_id=entity_id,
        target_roles=roles or None, dedupe_key=dedupe_key, priority=priority)
    db.add(n)
    db.flush()
    queue_event(db, "notification.created", entity_type="notification",
                entity_id=n.id,
                payload={"notification": notification_out(n)},
                target_roles=roles)
    return n, True


def _disabled_types(db, user_id):
    return {p.type for p in db.query(NotificationPreference)
            .filter_by(user_id=user_id, enabled=False).all()}


def list_for_user(db, user, *, unread_only=False, limit=50):
    disabled = _disabled_types(db, user.id)
    read_ids = {r.notification_id for r in db.query(NotificationRead)
                .filter_by(user_id=user.id).all()}
    rows = (db.query(StaffNotification)
            .order_by(StaffNotification.id.desc()).limit(500).all())
    visible = []
    for n in rows:
        if n.type in disabled:
            continue
        if not visible_to_roles(n.target_roles, user.role_names):
            continue
        visible.append(n)
    unread = sum(1 for n in visible if n.id not in read_ids)
    items = [n for n in visible if not unread_only or n.id not in read_ids]
    return unread, [notification_out(n, n.id in read_ids)
                    for n in items[:max(1, min(limit, 200))]]


def mark_read(db, user, notification_id):
    n = db.get(StaffNotification, notification_id)
    if n is None or not visible_to_roles(n.target_roles, user.role_names):
        return None
    if not db.query(NotificationRead).filter_by(
            notification_id=n.id, user_id=user.id).first():
        db.add(NotificationRead(notification_id=n.id, user_id=user.id))
    n.is_read = True  # legacy flag, kept in sync
    return n


def mark_all_read(db, user):
    _, items = list_for_user(db, user, unread_only=True, limit=500)
    for item in items:
        mark_read(db, user, item["id"])
    return len(items)


def get_preferences(db, user):
    rows = {p.type: p.enabled for p in db.query(NotificationPreference)
            .filter_by(user_id=user.id).all()}
    return [{"type": t, "enabled": rows.get(t, True)}
            for t in NOTIFICATION_TYPES]


def set_preference(db, user, type_, enabled):
    row = db.query(NotificationPreference).filter_by(
        user_id=user.id, type=type_).first()
    if row is None:
        row = NotificationPreference(user_id=user.id, type=type_)
        db.add(row)
    row.enabled = bool(enabled)
    db.flush()
    return {"type": type_, "enabled": row.enabled}


# ---------- generation helpers ----------
def notify_order_ready(db, order):
    where = f"Table {order.table_number}" if order.table_number else "À emporter"
    return create_notification(
        db, "ORDER_READY",
        title=f"Commande prête — {where}",
        message=f"Commande {order.order_number} prête à servir.",
        order_id=order.id, entity_type="order", entity_id=order.id,
        dedupe_key=f"order_ready:{order.id}", priority="HIGH")


def _low_stock_dedupe(ingredient_id, when=None):
    day = (when or datetime.now(timezone.utc)).strftime("%Y%m%d")
    return f"low_stock:{ingredient_id}:{day}"


def notify_low_stock(db, ingredient):
    return create_notification(
        db, "LOW_STOCK",
        title=f"Stock faible — {ingredient.name}",
        message=(f"Il reste {Decimal(str(ingredient.current_stock))} "
                 f"{ingredient.unit} (seuil {Decimal(str(ingredient.min_stock))} "
                 f"{ingredient.unit})."),
        entity_type="ingredient", entity_id=ingredient.id,
        dedupe_key=_low_stock_dedupe(ingredient.id), priority="HIGH")


def maybe_notify_low_stock_crossing(db, ingredient, before, after):
    """Notify once (per day) when stock crosses down to/below the minimum."""
    minimum = Decimal(str(ingredient.min_stock))
    if Decimal(str(before)) > minimum >= Decimal(str(after)):
        return notify_low_stock(db, ingredient)
    return None, False


def scan_low_stock(db):
    created = 0
    rows = (db.query(Ingredient)
            .filter(Ingredient.deleted_at.is_(None),
                    Ingredient.is_active.is_(True)).all())
    for ing in rows:
        if ing.is_low_stock:
            _, was_created = notify_low_stock(db, ing)
            created += int(was_created)
    return created


def _aware(dt):
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def scan_reservation_reminders(db, now=None, lead_minutes=None):
    """Remind staff about reservations starting within the lead window."""
    now = now or datetime.now(timezone.utc)
    lead = lead_minutes if lead_minutes is not None \
        else settings.RESERVATION_REMINDER_LEAD_MINUTES
    horizon = now + timedelta(minutes=lead)
    created = 0
    rows = (db.query(Reservation)
            .filter(Reservation.status.in_(["PENDING", "CONFIRMED"]),
                    Reservation.reminder_sent_at.is_(None)).all())
    for r in rows:
        starts = _aware(r.starts_at)
        if not (now - timedelta(minutes=30) <= starts <= horizon):
            continue
        table = f"Table {r.table.name}" if r.table else "Table à assigner"
        _, was_created = create_notification(
            db, "RESERVATION_REMINDER",
            title=f"Réservation bientôt — {r.customer_name}",
            message=(f"{table} · {r.party_size} personne(s) · "
                     f"à {starts.strftime('%H:%M')} UTC."),
            entity_type="reservation", entity_id=r.id,
            dedupe_key=f"reservation_reminder:{r.id}:{starts.isoformat()}",
            priority="HIGH")
        r.reminder_sent_at = now
        created += int(was_created)
    return created
