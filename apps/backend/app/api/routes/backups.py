"""Backup API (Milestone 6). Restore is the most sensitive operation in
the system: backups.restore permission (SUPER_ADMIN/OWNER by default),
explicit typed confirmation, archive verification and a verified
safeguard copy of the current database before anything is overwritten."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.deps import require_perm
from app.database.session import get_db
from app.models import BackupRecord
from app.schemas import BackupSettingsIn, RestoreIn
from app.services import audit
from app.services import backup as svc
from app.services.notifications import create_notification

router = APIRouter(prefix="/api/backups", tags=["backups"])


def _get_record(db, bid):
    record = db.get(BackupRecord, bid)
    if record is None:
        raise HTTPException(404, "Backup not found")
    return record


def _error_status(exc):
    return 409 if "in progress" in str(exc) else 422


@router.get("")
def list_backups(db: Session = Depends(get_db),
                 user=Depends(require_perm("backups.view"))):
    rows = db.query(BackupRecord).order_by(BackupRecord.id.desc()).limit(100).all()
    return {"items": [svc._record_out(r) for r in rows],
            "settings": svc.get_backup_settings(db)}


@router.get("/settings")
def read_settings(db: Session = Depends(get_db),
                  user=Depends(require_perm("backups.view"))):
    return svc.get_backup_settings(db)


@router.put("/settings")
def update_settings(data: BackupSettingsIn, db: Session = Depends(get_db),
                    user=Depends(require_perm("backups.manage"))):
    values = data.model_dump(exclude_unset=True)
    result = svc.set_backup_settings(db, values)
    audit(db, user.id, "backup_settings_updated", "settings", None, values)
    db.commit()
    return result


@router.post("", status_code=201)
def create_backup(db: Session = Depends(get_db),
                  user=Depends(require_perm("backups.manage"))):
    try:
        record = svc.create_backup(db, kind="MANUAL", user_id=user.id)
    except svc.BackupError as exc:
        raise HTTPException(_error_status(exc), str(exc))
    return svc._record_out(record)


@router.post("/import", status_code=201)
async def import_backup(file: UploadFile = File(...),
                        db: Session = Depends(get_db),
                        user=Depends(require_perm("backups.restore"))):
    data = await file.read()
    try:
        record = svc.import_backup(db, file.filename, data, user_id=user.id)
    except svc.BackupError as exc:
        raise HTTPException(_error_status(exc), str(exc))
    return svc._record_out(record)


@router.get("/{bid}/download")
def download_backup(bid: int, db: Session = Depends(get_db),
                    user=Depends(require_perm("backups.manage"))):
    record = _get_record(db, bid)
    if record.status != "SUCCESS" or not record.filename:
        raise HTTPException(409, "Only a successful backup can be downloaded")
    path = svc.backup_dir() / Path(record.filename).name
    if not path.is_file():
        raise HTTPException(404, "Backup file missing on server")
    audit(db, user.id, "backup_downloaded", "backup", record.id,
          {"filename": record.filename})
    db.commit()
    return FileResponse(path, filename=record.filename,
                        media_type="application/octet-stream")


@router.post("/{bid}/verify")
def verify_backup(bid: int, db: Session = Depends(get_db),
                  user=Depends(require_perm("backups.manage"))):
    record = _get_record(db, bid)
    if not record.filename:
        raise HTTPException(409, "Backup has no file to verify")
    path = svc.backup_dir() / Path(record.filename).name
    try:
        manifest = svc.verify_archive(path)
        if record.sha256 and manifest["_archive_sha256"] != record.sha256:
            raise svc.BackupError(
                "Archive checksum differs from the recorded backup checksum")
    except svc.BackupError as exc:
        record.status = "FAILED"
        record.error = f"Verification failed: {exc}"[:1000]
        audit(db, user.id, "backup_verification_failed", "backup",
              record.id, {"error": str(exc)})
        create_notification(
            db, "BACKUP_FAILURE", title="Sauvegarde corrompue détectée",
            message=f"{record.filename} : {exc}",
            entity_type="backup", entity_id=record.id, priority="HIGH")
        db.commit()
        raise HTTPException(422, str(exc))
    record.verified_at = datetime.now(timezone.utc)
    record.sha256 = manifest["_archive_sha256"]
    record.size_bytes = manifest["_archive_size_bytes"]
    audit(db, user.id, "backup_verified", "backup", record.id, {})
    db.commit()
    db.refresh(record)
    return {"ok": True, "backup": svc._record_out(record)}


@router.post("/{bid}/restore")
def restore_backup(bid: int, data: RestoreIn, db: Session = Depends(get_db),
                   user=Depends(require_perm("backups.restore"))):
    record = _get_record(db, bid)
    if not data.confirm or data.confirmation_text.strip().upper() != "RESTAURER":
        raise HTTPException(
            422, "Restore requires confirm=true and confirmation_text='RESTAURER'")
    filename = record.filename
    try:
        result = svc.restore_backup(db, record, user_id=user.id)
    except svc.BackupError as exc:
        raise HTTPException(_error_status(exc), str(exc))
    return {"ok": True, "filename": filename, **result}


@router.delete("/{bid}")
def delete_backup(bid: int, db: Session = Depends(get_db),
                  user=Depends(require_perm("backups.manage"))):
    record = _get_record(db, bid)
    if record.status == "SUCCESS" and record.kind != "SAFEGUARD":
        others = (db.query(BackupRecord)
                  .filter(BackupRecord.status == "SUCCESS",
                          BackupRecord.kind != "SAFEGUARD",
                          BackupRecord.id != record.id).count())
        if others == 0:
            raise HTTPException(409, "Cannot delete the last successful backup")
    if record.filename:
        (svc.backup_dir() / Path(record.filename).name).unlink(missing_ok=True)
    audit(db, user.id, "backup_deleted", "backup", record.id,
          {"filename": record.filename})
    db.delete(record)
    db.commit()
    return {"ok": True}
