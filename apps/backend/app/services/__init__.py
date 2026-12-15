from app.models import AuditLog
def audit(db,user_id,action,entity,entity_id=None,metadata=None):
    db.add(AuditLog(user_id=user_id,action=action,entity=entity,entity_id=str(entity_id) if entity_id is not None else None,audit_metadata=metadata or {}))
