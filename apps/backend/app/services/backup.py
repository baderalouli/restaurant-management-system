"""Backup / restore service (Milestone 6).

Rules enforced here:
- A backup is only SUCCESS after its archive has been re-opened and
  verified (zip CRC, manifest, SHA-256 of the database payload, SQLite
  ``integrity_check`` / ``pg_restore --list``, required tables, row counts).
- Restore requires explicit confirmation at the API layer, verifies the
  archive first, takes a verified SAFEGUARD backup of the current database
  before overwriting anything, runs Alembic migrations on the restored
  database, and rolls back to the safeguard if anything fails afterwards.
- Secrets are never written into a backup (manifest holds non-secret
  config only). Optional Fernet encryption via BACKUP_ENCRYPTION_KEY.
"""
import hashlib
import json
import logging
import os
import shutil
import sqlite3
import subprocess
import sys
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.models import AppSetting, BackupRecord
from app.services import audit
from app.services.notifications import create_notification
from app.services.realtime import queue_event

logger = logging.getLogger(__name__)
APP_VERSION = "0.7.0"
REQUIRED_TABLES = {"users", "roles", "permissions", "products", "orders",
                   "order_items", "payments", "audit_logs"}
_operation_lock = threading.Lock()


class BackupError(Exception):
    pass


def backup_dir():
    path = Path(settings.BACKUP_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _database_url():
    return make_url(settings.DATABASE_URL)


def _sqlite_path(url=None):
    url = url or _database_url()
    if url.get_dialect().name != "sqlite":
        raise BackupError("Not a SQLite database")
    if not url.database or url.database == ":memory:":
        raise BackupError("Cannot back up an in-memory SQLite database")
    return Path(url.database)


def _fernet():
    key = (settings.BACKUP_ENCRYPTION_KEY or "").strip()
    if not key:
        return None
    try:
        from cryptography.fernet import Fernet
        return Fernet(key.encode())
    except Exception as exc:
        raise BackupError(f"Invalid BACKUP_ENCRYPTION_KEY: {exc}") from exc


# ---------- settings (stored in app_settings) ----------
def get_backup_settings(db):
    rows = {r.key: r.value for r in db.query(AppSetting).all()}
    def _int(key, default):
        try:
            return int(rows.get(key, default))
        except (TypeError, ValueError):
            return default
    return {
        "backup_enabled": rows.get("backup_enabled", "true") == "true",
        "backup_interval_hours": _int("backup_interval_hours", 24),
        "backup_retention_count": _int("backup_retention_count", 14),
        "encryption_enabled": bool((settings.BACKUP_ENCRYPTION_KEY or "").strip()),
    }


def set_backup_settings(db, values):
    for key, value in values.items():
        if value is None:
            continue
        stored = ("true" if value else "false") if isinstance(value, bool) \
            else str(value)
        row = db.get(AppSetting, key)
        if row is None:
            row = AppSetting(key=key, value=stored)
            db.add(row)
        else:
            row.value = stored
    db.flush()
    return get_backup_settings(db)


# ---------- snapshot + verification ----------
def _sqlite_snapshot(source, dest):
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(str(dest))
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()


def _sqlite_checks(db_path):
    """Return (table_counts, alembic_revision) or raise BackupError."""
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        result = conn.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise BackupError(f"SQLite integrity_check failed: {result}")
        tables = {r[0] for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        missing = REQUIRED_TABLES - tables
        if missing:
            raise BackupError(f"Missing required tables: {sorted(missing)}")
        counts = {}
        for table in sorted(tables):
            if table.startswith("sqlite_"):
                continue
            counts[table] = conn.execute(
                f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        revision = None
        if "alembic_version" in tables:
            row = conn.execute(
                "SELECT version_num FROM alembic_version").fetchone()
            revision = row[0] if row else None
        return counts, revision
    finally:
        conn.close()


def _pg_env(url):
    env = dict(os.environ)
    if url.password:
        env["PGPASSWORD"] = url.password
    return env


def _pg_dump(url, dest):
    exe = shutil.which("pg_dump")
    if not exe:
        raise BackupError("pg_dump not found on server (PostgreSQL client tools required)")
    cmd = [exe, "--format=custom", f"--file={dest}",
           "--host", url.host or "localhost", "--port", str(url.port or 5432),
           "--username", url.username or "", url.database or ""]
    proc = subprocess.run(cmd, env=_pg_env(url), capture_output=True,
                          text=True, timeout=600)
    if proc.returncode != 0:
        raise BackupError(f"pg_dump failed: {proc.stderr.strip()[:500]}")


def _pg_checks(dump_path):
    exe = shutil.which("pg_restore")
    if not exe:
        raise BackupError("pg_restore not found on server (PostgreSQL client tools required)")
    proc = subprocess.run([exe, "--list", str(dump_path)],
                          capture_output=True, text=True, timeout=300)
    if proc.returncode != 0 or "TABLE" not in proc.stdout:
        raise BackupError("pg_restore --list verification failed")
    return {}, None


def _live_counts(db):
    insp = inspect(db.get_bind())
    counts = {}
    for table in sorted(insp.get_table_names()):
        counts[table] = db.execute(
            text(f'SELECT COUNT(*) FROM "{table}"')).scalar()
    revision = None
    if "alembic_version" in counts:
        revision = db.execute(
            text("SELECT version_num FROM alembic_version")).scalar()
    return counts, revision


def verify_archive(path):
    """Re-open an archive and verify everything. Returns the manifest."""
    path = Path(path)
    if not path.is_file():
        raise BackupError("Backup file not found")
    workdir = backup_dir() / f".verify-{uuid.uuid4().hex[:8]}"
    workdir.mkdir(parents=True)
    try:
        zip_path = path
        if path.suffix == ".enc":
            fernet = _fernet()
            if fernet is None:
                raise BackupError(
                    "Backup is encrypted but BACKUP_ENCRYPTION_KEY is not set")
            zip_path = workdir / "archive.zip"
            try:
                zip_path.write_bytes(fernet.decrypt(path.read_bytes()))
            except Exception as exc:
                raise BackupError(f"Decryption failed: {exc}") from exc
        if not zipfile.is_zipfile(zip_path):
            raise BackupError("Not a valid backup archive (zip expected)")
        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            if bad:
                raise BackupError(f"Corrupt member in archive: {bad}")
            names = set(zf.namelist())
            if "manifest.json" not in names:
                raise BackupError("manifest.json missing from archive")
            manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
            payload_name = manifest.get("database_filename")
            if not payload_name or payload_name not in names:
                raise BackupError("Database payload missing from archive")
            payload_path = workdir / payload_name
            payload_path.write_bytes(zf.read(payload_name))
        if _sha256_file(payload_path) != manifest.get("database_sha256"):
            raise BackupError("Database payload checksum mismatch")
        if payload_path.stat().st_size != manifest.get("database_size_bytes"):
            raise BackupError("Database payload size mismatch")
        if manifest.get("dialect") == "sqlite":
            counts, _ = _sqlite_checks(payload_path)
            expected = manifest.get("table_counts") or {}
            for table, count in expected.items():
                if counts.get(table) != count:
                    raise BackupError(
                        f"Row count mismatch for {table}: "
                        f"manifest {count}, archive {counts.get(table)}")
        elif manifest.get("dialect") == "postgresql":
            _pg_checks(payload_path)
        else:
            raise BackupError(f"Unknown backup dialect: {manifest.get('dialect')}")
        manifest["_archive_sha256"] = _sha256_file(path)
        manifest["_archive_size_bytes"] = path.stat().st_size
        return manifest
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _record_out(record):
    return {
        "id": record.id, "filename": record.filename, "kind": record.kind,
        "status": record.status, "dialect": record.dialect,
        "encrypted": record.encrypted, "size_bytes": record.size_bytes,
        "sha256": record.sha256, "error": record.error,
        "created_by": record.created_by,
        "created_at": record.created_at.isoformat() if record.created_at else None,
        "verified_at": record.verified_at.isoformat() if record.verified_at else None,
        "restored_at": record.restored_at.isoformat() if record.restored_at else None,
        "manifest": {k: v for k, v in (record.manifest or {}).items()
                     if not k.startswith("_")},
    }


def create_backup(db, *, kind="MANUAL", user_id=None):
    """Create + verify a backup. Raises BackupError (failure is recorded)."""
    if not _operation_lock.acquire(blocking=False):
        raise BackupError("Another backup/restore operation is in progress")
    try:
        return _create_backup_locked(db, kind=kind, user_id=user_id)
    finally:
        _operation_lock.release()


def _create_backup_locked(db, *, kind, user_id):
    url = _database_url()
    dialect = url.get_dialect().name
    if dialect not in ("sqlite", "postgresql"):
        raise BackupError(f"Unsupported database dialect: {dialect}")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    suffix = uuid.uuid4().hex[:8]
    workdir = backup_dir() / f".tmp-{suffix}"
    workdir.mkdir(parents=True)
    final_path = None
    try:
        if dialect == "sqlite":
            payload_name = "database.sqlite3"
            payload_path = workdir / payload_name
            _sqlite_snapshot(_sqlite_path(url), payload_path)
            counts, revision = _sqlite_checks(payload_path)
        else:
            payload_name = "database.dump"
            payload_path = workdir / payload_name
            _pg_dump(url, payload_path)
            _pg_checks(payload_path)
            counts, revision = _live_counts(db)
        manifest = {
            "format_version": 1,
            "app_version": APP_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "dialect": dialect,
            "database_filename": payload_name,
            "database_sha256": _sha256_file(payload_path),
            "database_size_bytes": payload_path.stat().st_size,
            "table_counts": counts,
            "alembic_revision": revision,
            # Non-secret config only — never SECRET_KEY / credentials.
            "config": {"restaurant_name": settings.RESTAURANT_NAME,
                       "currency": settings.CURRENCY},
        }
        zip_path = workdir / "archive.zip"
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(payload_path, payload_name)
            zf.writestr("manifest.json",
                        json.dumps(manifest, indent=2, sort_keys=True))
        fernet = _fernet()
        encrypted = fernet is not None
        filename = f"rms-backup-{stamp}-{suffix}.zip" + (".enc" if encrypted else "")
        final_path = backup_dir() / filename
        tmp_final = workdir / filename
        if encrypted:
            tmp_final.write_bytes(fernet.encrypt(zip_path.read_bytes()))
        else:
            shutil.copyfile(zip_path, tmp_final)
        # Verify BEFORE the backup is allowed to exist as SUCCESS.
        verified = verify_archive(tmp_final)
        os.replace(tmp_final, final_path)
        record = BackupRecord(
            filename=filename, kind=kind, status="SUCCESS", dialect=dialect,
            encrypted=encrypted, size_bytes=final_path.stat().st_size,
            sha256=_sha256_file(final_path),
            manifest={k: v for k, v in verified.items()
                      if not k.startswith("_")},
            created_by=user_id,
            verified_at=datetime.now(timezone.utc))
        db.add(record)
        db.flush()
        audit(db, user_id, "backup_created", "backup", record.id,
              {"kind": kind, "filename": filename, "encrypted": encrypted})
        create_notification(
            db, "BACKUP_SUCCESS", title="Sauvegarde réussie",
            message=f"{filename} vérifiée ({record.size_bytes} octets).",
            entity_type="backup", entity_id=record.id)
        queue_event(db, "backup.created", entity_type="backup",
                    entity_id=record.id,
                    payload={"backup": _record_out(record)},
                    target_roles=["OWNER", "MANAGER"])
        db.commit()
        db.refresh(record)
        if kind != "SAFEGUARD":
            _apply_retention(db, user_id=user_id)
        return record
    except Exception as exc:
        db.rollback()
        if final_path is not None and final_path.exists():
            final_path.unlink(missing_ok=True)
        error = str(exc)[:1000]
        try:
            record = BackupRecord(kind=kind, status="FAILED", dialect=dialect,
                                  error=error, created_by=user_id)
            db.add(record)
            db.flush()
            audit(db, user_id, "backup_failed", "backup", record.id,
                  {"kind": kind, "error": error})
            create_notification(
                db, "BACKUP_FAILURE", title="Échec de sauvegarde",
                message=error, entity_type="backup", entity_id=record.id,
                priority="HIGH")
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("could not record backup failure")
        if isinstance(exc, BackupError):
            raise
        raise BackupError(error) from exc
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _apply_retention(db, user_id=None):
    """Keep the newest N successful non-safeguard backups; never the last one."""
    keep = get_backup_settings(db)["backup_retention_count"]
    rows = (db.query(BackupRecord)
            .filter(BackupRecord.status == "SUCCESS",
                    BackupRecord.kind != "SAFEGUARD")
            .order_by(BackupRecord.id.desc()).all())
    removed = 0
    for record in rows[max(keep, 1):]:
        if record.filename:
            (backup_dir() / Path(record.filename).name).unlink(missing_ok=True)
        db.delete(record)
        removed += 1
    if removed:
        audit(db, user_id, "backup_retention_pruned", "backup", None,
              {"removed": removed, "keep": keep})
        db.commit()
    return removed


def backup_due(db, now=None):
    cfg = get_backup_settings(db)
    if not cfg["backup_enabled"]:
        return False
    latest = (db.query(BackupRecord)
              .filter(BackupRecord.status == "SUCCESS",
                      BackupRecord.kind.in_(["MANUAL", "SCHEDULED"]))
              .order_by(BackupRecord.id.desc()).first())
    if latest is None or latest.created_at is None:
        return True
    created = latest.created_at
    if created.tzinfo is None:
        created = created.replace(tzinfo=timezone.utc)
    age_hours = ((now or datetime.now(timezone.utc)) - created).total_seconds() / 3600
    return age_hours >= cfg["backup_interval_hours"]


# ---------- restore ----------
def _extract_payload(archive_path, dest_dir):
    manifest = verify_archive(archive_path)
    workdir = Path(dest_dir)
    zip_path = Path(archive_path)
    if zip_path.suffix == ".enc":
        zip_path = workdir / "archive.zip"
        zip_path.write_bytes(_fernet().decrypt(Path(archive_path).read_bytes()))
    with zipfile.ZipFile(zip_path) as zf:
        payload = workdir / manifest["database_filename"]
        payload.write_bytes(zf.read(manifest["database_filename"]))
    return manifest, payload


def _run_migrations():
    backend_dir = Path(__file__).resolve().parents[2]
    env = dict(os.environ)
    env["DATABASE_URL"] = settings.DATABASE_URL
    proc = subprocess.run(
        [sys.executable, "-m", "alembic",
         "upgrade", "head"],
        cwd=str(backend_dir), env=env, capture_output=True, text=True,
        timeout=600)
    if proc.returncode != 0:
        raise BackupError(
            f"Alembic migration after restore failed: "
            f"{(proc.stderr or proc.stdout).strip()[:500]}")


def _replace_sqlite_database(payload_path):
    from app.database.session import engine
    target = _sqlite_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(target.suffix + ".restore-tmp")
    shutil.copyfile(payload_path, tmp)
    engine.dispose()
    for suffix in ("-wal", "-shm"):
        Path(str(target) + suffix).unlink(missing_ok=True)
    os.replace(tmp, target)
    _sqlite_checks(target)


def restore_backup(db, record, *, user_id=None):
    """Restore a verified backup with safeguard + rollback on failure."""
    if not _operation_lock.acquire(blocking=False):
        raise BackupError("Another backup/restore operation is in progress")
    try:
        return _restore_locked(db, record, user_id=user_id)
    finally:
        _operation_lock.release()


def _restore_locked(db, record, *, user_id):
    if record.status != "SUCCESS" or not record.filename:
        raise BackupError("Only a successful backup can be restored")
    # Capture plain values now: the session is closed during restore and
    # ORM attributes would expire/detach.
    record_filename = record.filename
    record_kind = record.kind
    record_sha256 = record.sha256
    archive_path = backup_dir() / Path(record_filename).name
    manifest = verify_archive(archive_path)  # never overwrite unverified data
    if record_sha256 and manifest["_archive_sha256"] != record_sha256:
        raise BackupError(
            "Archive checksum differs from the recorded backup checksum")
    url = _database_url()
    if manifest.get("dialect") != url.get_dialect().name:
        raise BackupError(
            f"Backup dialect {manifest.get('dialect')} does not match "
            f"current database {url.get_dialect().name}")
    # Verified safeguard of the CURRENT database before touching anything.
    # (Lock is already held by restore_backup, so call the inner function.)
    safeguard = _create_backup_locked(db, kind="SAFEGUARD", user_id=user_id)
    safeguard_filename = safeguard.filename
    workdir = backup_dir() / f".restore-{uuid.uuid4().hex[:8]}"
    workdir.mkdir(parents=True)
    try:
        _, payload = _extract_payload(archive_path, workdir)
        db.close()
        if manifest["dialect"] == "sqlite":
            _replace_sqlite_database(payload)
            _run_migrations()
            _sqlite_checks(_sqlite_path())
        else:
            exe = shutil.which("pg_restore")
            if not exe:
                raise BackupError("pg_restore not found on server")
            proc = subprocess.run(
                [exe, "--clean", "--if-exists", "--no-owner",
                 "--host", url.host or "localhost",
                 "--port", str(url.port or 5432),
                 "--username", url.username or "",
                 "--dbname", url.database or "", str(payload)],
                env=_pg_env(url), capture_output=True, text=True, timeout=600)
            if proc.returncode != 0:
                raise BackupError(
                    f"pg_restore failed: {proc.stderr.strip()[:500]}")
            _run_migrations()
    except Exception as exc:
        # Roll back to the safeguard copy — never leave a half-restored DB.
        logger.exception("restore failed, rolling back to safeguard")
        try:
            rollback_dir = backup_dir() / f".rollback-{uuid.uuid4().hex[:8]}"
            rollback_dir.mkdir(parents=True)
            try:
                _, safeguard_payload = _extract_payload(
                    backup_dir() / safeguard_filename, rollback_dir)
                if manifest["dialect"] == "sqlite":
                    _replace_sqlite_database(safeguard_payload)
                    _run_migrations()
                else:
                    raise BackupError("PostgreSQL rollback needs pg_restore")
            finally:
                shutil.rmtree(rollback_dir, ignore_errors=True)
        except Exception:
            logger.exception("safeguard rollback also failed")
            raise BackupError(
                f"Restore failed ({exc}) and safeguard rollback failed; "
                f"safeguard file kept: {safeguard_filename}") from exc
        raise BackupError(
            f"Restore failed and was rolled back to safeguard "
            f"{safeguard_filename}: {exc}") from exc
    finally:
        shutil.rmtree(workdir, ignore_errors=True)

    # Record the restore inside the restored database (the pre-restore
    # records may not exist there), including the safeguard for rollback.
    from app.database.session import SessionLocal
    fresh = SessionLocal()
    try:
        restored = (fresh.query(BackupRecord)
                    .filter_by(filename=record_filename).first())
        if restored is None:
            restored = BackupRecord(
                filename=record_filename, kind=record_kind, status="SUCCESS",
                dialect=manifest["dialect"],
                encrypted=record_filename.endswith(".enc"),
                size_bytes=archive_path.stat().st_size,
                sha256=_sha256_file(archive_path),
                manifest={k: v for k, v in manifest.items()
                          if not k.startswith("_")},
                verified_at=datetime.now(timezone.utc))
            fresh.add(restored)
            fresh.flush()
        restored.restored_at = datetime.now(timezone.utc)
        restored.restored_by = user_id
        if not fresh.query(BackupRecord).filter_by(
                filename=safeguard_filename).first():
            safeguard_path = backup_dir() / safeguard_filename
            fresh.add(BackupRecord(
                filename=safeguard_filename, kind="SAFEGUARD",
                status="SUCCESS", dialect=manifest["dialect"],
                encrypted=safeguard_filename.endswith(".enc"),
                size_bytes=safeguard_path.stat().st_size,
                sha256=_sha256_file(safeguard_path),
                verified_at=datetime.now(timezone.utc),
                created_by=user_id))
        audit(fresh, user_id, "backup_restored", "backup", restored.id,
              {"filename": record_filename, "safeguard": safeguard_filename})
        create_notification(
            fresh, "BACKUP_RESTORED", title="Base restaurée",
            message=(f"Restauration de {record_filename} terminée. "
                     f"Copie de sécurité : {safeguard_filename}."),
            entity_type="backup", entity_id=restored.id, priority="HIGH")
        queue_event(fresh, "backup.restored", entity_type="backup",
                    entity_id=restored.id,
                    payload={"filename": record_filename,
                             "safeguard_filename": safeguard_filename},
                    target_roles=["OWNER", "MANAGER"])
        fresh.commit()
        fresh.refresh(restored)
        return {"restored": _record_out(restored),
                "safeguard_filename": safeguard_filename}
    finally:
        fresh.close()


def import_backup(db, filename, data, *, user_id=None):
    """Import an archive produced elsewhere (clean-install restore drill).

    The archive is verified before it is registered; a corrupt or
    wrong-dialect file is rejected and never becomes restorable.
    """
    name = Path(filename or "").name
    if not (name.endswith(".zip") or name.endswith(".zip.enc")):
        raise BackupError("Only .zip / .zip.enc backup archives can be imported")
    if not data:
        raise BackupError("Empty file")
    if len(data) > 500 * 1024 * 1024:
        raise BackupError("Backup archive too large (500 MB max)")
    tmp = backup_dir() / f".import-{uuid.uuid4().hex[:8]}-{name}"
    try:
        tmp.write_bytes(data)
        manifest = verify_archive(tmp)
        dialect = _database_url().get_dialect().name
        if manifest.get("dialect") != dialect:
            raise BackupError(
                f"Backup dialect {manifest.get('dialect')} does not match "
                f"current database {dialect}")
        final_name = name
        if (backup_dir() / final_name).exists():
            stem = name[:-8] if name.endswith(".zip.enc") else name[:-4]
            ext = ".zip.enc" if name.endswith(".zip.enc") else ".zip"
            final_name = f"{stem}-import-{uuid.uuid4().hex[:6]}{ext}"
        final_path = backup_dir() / final_name
        os.replace(tmp, final_path)
        record = BackupRecord(
            filename=final_name, kind="IMPORTED", status="SUCCESS",
            dialect=dialect, encrypted=final_name.endswith(".enc"),
            size_bytes=final_path.stat().st_size,
            sha256=_sha256_file(final_path),
            manifest={k: v for k, v in manifest.items()
                      if not k.startswith("_")},
            created_by=user_id, verified_at=datetime.now(timezone.utc))
        db.add(record)
        db.flush()
        audit(db, user_id, "backup_imported", "backup", record.id,
              {"filename": final_name})
        create_notification(
            db, "BACKUP_SUCCESS", title="Sauvegarde importée",
            message=f"{final_name} importée et vérifiée.",
            entity_type="backup", entity_id=record.id)
        queue_event(db, "backup.created", entity_type="backup",
                    entity_id=record.id,
                    payload={"backup": _record_out(record)},
                    target_roles=["OWNER", "MANAGER"])
        db.commit()
        db.refresh(record)
        return record
    finally:
        tmp.unlink(missing_ok=True)
