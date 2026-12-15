from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.database.session import get_db
from app.models import AuditLog
from app.core.deps import require_perm
router=APIRouter(prefix="/api/audit",tags=["audit"])
@router.get("")
def list_audit(db:Session=Depends(get_db),user=Depends(require_perm("audit.view"))):
    rows=db.query(AuditLog).order_by(AuditLog.id.desc()).limit(500).all()
    return [{"id":r.id,"user_id":r.user_id,"action":r.action,"entity":r.entity,"entity_id":r.entity_id,
    "created_at":r.created_at.isoformat() if r.created_at else None,"metadata":r.audit_metadata or {}} for r in rows]
