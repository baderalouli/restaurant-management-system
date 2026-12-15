"""Staff notifications API (Milestone 6): role-targeted, per-user read
state and preferences. Paths unchanged from the QR milestone."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.deps import require_perm
from app.database.session import get_db
from app.schemas import NotificationPreferenceIn
from app.services import audit
from app.services import notifications as svc

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("")
def list_notifications(unread_only: bool = False, limit: int = 50,
                       db: Session = Depends(get_db),
                       user=Depends(require_perm("notifications.view"))):
    unread, items = svc.list_for_user(db, user, unread_only=unread_only,
                                      limit=limit)
    return {"unread_count": unread, "items": items}


@router.post("/read-all")
def mark_all_read(db: Session = Depends(get_db),
                  user=Depends(require_perm("notifications.view"))):
    count = svc.mark_all_read(db, user)
    db.commit()
    return {"ok": True, "marked_read": count}


@router.post("/{nid}/read")
def mark_read(nid: int, db: Session = Depends(get_db),
              user=Depends(require_perm("notifications.view"))):
    if svc.mark_read(db, user, nid) is None:
        raise HTTPException(404, "Notification not found")
    db.commit()
    return {"ok": True}


@router.get("/preferences")
def get_preferences(db: Session = Depends(get_db),
                    user=Depends(require_perm("notifications.view"))):
    return {"items": svc.get_preferences(db, user)}


@router.put("/preferences")
def update_preference(data: NotificationPreferenceIn,
                      db: Session = Depends(get_db),
                      user=Depends(require_perm("notifications.view"))):
    if data.type not in svc.NOTIFICATION_TYPES:
        raise HTTPException(422, f"Unknown notification type {data.type}")
    result = svc.set_preference(db, user, data.type, data.enabled)
    db.commit()
    return result


@router.post("/scan")
def scan_now(db: Session = Depends(get_db),
             user=Depends(require_perm("notifications.manage"))):
    """Manual trigger of the scheduler scans (also runs automatically)."""
    reminders = svc.scan_reservation_reminders(db)
    low_stock = svc.scan_low_stock(db)
    audit(db, user.id, "notifications_scanned", "notification", None,
          {"reservation_reminders": reminders, "low_stock": low_stock})
    db.commit()
    return {"reservation_reminders_created": reminders,
            "low_stock_created": low_stock}
