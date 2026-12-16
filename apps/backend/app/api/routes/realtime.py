"""WebSocket real-time endpoint (Milestone 6).

Protocol (JSON messages):
- Client connects to /ws/events and must first send
  {"type": "auth", "token": "<JWT>"} (token never travels in the URL).
- Server replies {"type": "hello", "latest_event_id": N, ...}.
- Client may send {"type": "resume", "since": <last_event_id>} to receive
  missed persisted events, or {"type": "resync_required"} if it fell
  behind the retention window (frontend then refetches via REST).
- Server pushes events {"id", "type", "entity_type", "entity_id",
  "payload", "created_at"} filtered by the user's roles, plus periodic
  {"type": "ping"}; client answers {"type": "pong"} (optional).
Polling remains the fallback: nothing breaks if the socket drops.
"""
import asyncio
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, HTTPException
from sqlalchemy import func

from app.core.deps import authenticate_token
from app.database.session import SessionLocal
from app.models import RealtimeEvent
from app.services.realtime import Connection, event_out, hub, visible_to_user

logger = logging.getLogger(__name__)
router = APIRouter(tags=["realtime"])


def _latest_event_id(db):
    return db.query(func.max(RealtimeEvent.id)).scalar() or 0


async def _heartbeat(websocket):
    while True:
        await asyncio.sleep(30)
        await websocket.send_json({"type": "ping"})


@router.websocket("/ws/events")
async def events_ws(websocket: WebSocket):
    await websocket.accept()
    conn = None
    heartbeat = None
    try:
        try:
            first = await asyncio.wait_for(websocket.receive_json(), timeout=10)
        except Exception:
            await websocket.close(code=4401)
            return
        if not isinstance(first, dict) or first.get("type") != "auth" \
                or not first.get("token"):
            await websocket.close(code=4401)
            return
        db = SessionLocal()
        try:
            try:
                user, _ = authenticate_token(db, first["token"])
            except HTTPException:
                await websocket.close(code=4401)
                return
            roles = list(user.role_names)
            permissions = list(user.permission_names)
            user_id = user.id
            latest = _latest_event_id(db)
        finally:
            db.close()
        if "notifications.view" not in permissions:
            await websocket.close(code=4403)
            return
        conn = Connection(websocket=websocket, user_id=user_id,
                          roles=roles, permissions=permissions)
        hub.register(conn)
        await websocket.send_json({"type": "hello", "user_id": user_id,
                                   "roles": roles,
                                   "latest_event_id": latest})
        heartbeat = asyncio.create_task(_heartbeat(websocket))
        while True:
            message = await websocket.receive_json()
            if not isinstance(message, dict):
                continue
            if message.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
            elif message.get("type") == "resume":
                since = message.get("since") or 0
                try:
                    since = int(since)
                except (TypeError, ValueError):
                    since = 0
                db = SessionLocal()
                try:
                    oldest = db.query(func.min(RealtimeEvent.id)).scalar()
                    if since > 0 and oldest is not None and oldest > since + 1:
                        await websocket.send_json(
                            {"type": "resync_required",
                             "latest_event_id": _latest_event_id(db)})
                    rows = (db.query(RealtimeEvent)
                            .filter(RealtimeEvent.id > since)
                            .order_by(RealtimeEvent.id).limit(500).all())
                    for row in rows:
                        if visible_to_user(getattr(row, "target_user_id", None),
                                           row.target_roles, user_id, roles):
                            await websocket.send_json(event_out(row))
                    await websocket.send_json(
                        {"type": "resumed",
                         "latest_event_id": _latest_event_id(db)})
                finally:
                    db.close()
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("websocket session failed")
    finally:
        if heartbeat is not None:
            heartbeat.cancel()
        if conn is not None:
            hub.unregister(conn)
