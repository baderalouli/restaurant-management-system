"""Background scheduler (Milestone 6): scheduled backups + scans.

Runs inside the FastAPI lifespan as an asyncio task; the synchronous work
runs in a thread. Failures are logged and recorded (backup failures also
create a notification) — the loop never crashes the API.
"""
import asyncio
import logging

from app.core.config import settings
from app.database.session import SessionLocal
from app.services.backup import backup_due, create_backup, BackupError
from app.services.notifications import (scan_low_stock,
                                        scan_reservation_reminders)

logger = logging.getLogger(__name__)


def run_scheduled_jobs_once():
    """One scheduler tick. Returns a summary dict (used by tests)."""
    summary = {"reservation_reminders": 0, "low_stock_notifications": 0,
               "backup_created": False}
    db = SessionLocal()
    try:
        summary["reservation_reminders"] = scan_reservation_reminders(db)
        summary["low_stock_notifications"] = scan_low_stock(db)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("scheduled notification scan failed")
    finally:
        db.close()

    db = SessionLocal()
    try:
        if backup_due(db):
            create_backup(db, kind="SCHEDULED", user_id=None)
            summary["backup_created"] = True
    except BackupError:
        logger.exception("scheduled backup failed (recorded + notified)")
    except Exception:
        logger.exception("scheduled backup check failed")
    finally:
        db.close()
    return summary


async def scheduler_loop():
    interval = max(settings.SCHEDULER_INTERVAL_SECONDS, 5)
    while True:
        await asyncio.sleep(interval)
        try:
            await asyncio.to_thread(run_scheduled_jobs_once)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("scheduler tick failed")
