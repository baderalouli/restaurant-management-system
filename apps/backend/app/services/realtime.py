"""Real-time event hub (Milestone 6).

Events are persisted in ``realtime_events`` inside the same transaction as
the business change, then broadcast over WebSockets only after commit
(SQLAlchemy ``after_commit``), so clients never see rolled-back data.
A reconnecting client sends its last event id and receives the missed
events (bounded by REALTIME_EVENT_RETENTION); if it fell too far behind
it is told to resync (the frontend then refetches via REST — polling
remains the fallback everywhere).
"""
import asyncio
import logging
from dataclasses import dataclass, field

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import RealtimeEvent

logger = logging.getLogger(__name__)


def visible_to_roles(target_roles, user_roles):
    """Empty target = all staff; SUPER_ADMIN sees everything."""
    if not target_roles:
        return True
    roles = set(user_roles or [])
    return "SUPER_ADMIN" in roles or bool(roles & set(target_roles))


def visible_to_user(target_user_id, target_roles, user_id, user_roles):
    """User-targeted events/notifications go to that user only — not even
    SUPER_ADMIN. Otherwise fall back to role visibility."""
    if target_user_id is not None:
        return user_id is not None and int(target_user_id) == int(user_id)
    return visible_to_roles(target_roles, user_roles)


def event_out(row):
    return {
        "id": row.id,
        "type": row.type,
        "entity_type": row.entity_type,
        "entity_id": row.entity_id,
        "payload": row.payload or {},
        "target_roles": row.target_roles or [],
        "target_user_id": getattr(row, "target_user_id", None),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


@dataclass(eq=False)
class Connection:
    websocket: object
    user_id: int
    roles: list = field(default_factory=list)
    permissions: list = field(default_factory=list)


class RealtimeHub:
    def __init__(self):
        self.connections = set()
        self.loop = None

    def register(self, conn):
        self.connections.add(conn)
        try:
            self.loop = asyncio.get_running_loop()
        except RuntimeError:
            pass

    def unregister(self, conn):
        self.connections.discard(conn)

    async def broadcast(self, message):
        dead = []
        for conn in list(self.connections):
            if not visible_to_user(message.get("target_user_id"),
                                   message.get("target_roles"),
                                   conn.user_id, conn.roles):
                continue
            try:
                await conn.websocket.send_json(message)
            except Exception:  # client vanished mid-send
                dead.append(conn)
        for conn in dead:
            self.unregister(conn)

    def broadcast_threadsafe(self, message):
        loop = self.loop
        if loop is None or loop.is_closed() or not self.connections:
            return
        try:
            asyncio.run_coroutine_threadsafe(self.broadcast(message), loop)
        except RuntimeError:
            logger.debug("realtime broadcast skipped (loop unavailable)")


hub = RealtimeHub()


def queue_event(db, type_, *, entity_type=None, entity_id=None, payload=None,
                target_roles=None, target_user_id=None):
    """Persist an event in the caller's transaction; broadcast after commit.

    With target_user_id set, only that user receives the event.
    """
    row = RealtimeEvent(type=type_, entity_type=entity_type,
                        entity_id=entity_id, payload=payload or {},
                        target_roles=list(target_roles) if target_roles else None,
                        target_user_id=target_user_id)
    db.add(row)
    db.flush()
    db.info.setdefault("pending_realtime_events", []).append(event_out(row))
    # Opportunistic retention pruning (cheap, ~1% of events).
    if row.id % 100 == 0:
        cutoff = row.id - max(settings.REALTIME_EVENT_RETENTION, 100)
        if cutoff > 0:
            (db.query(RealtimeEvent)
             .filter(RealtimeEvent.id <= cutoff)
             .delete(synchronize_session=False))
    return row


@event.listens_for(Session, "after_commit")
def _broadcast_after_commit(session):
    pending = session.info.pop("pending_realtime_events", [])
    for message in pending:
        hub.broadcast_threadsafe(message)


@event.listens_for(Session, "after_rollback")
def _discard_after_rollback(session):
    session.info.pop("pending_realtime_events", None)
