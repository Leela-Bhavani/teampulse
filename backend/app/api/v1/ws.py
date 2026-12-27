"""Authenticated WebSocket endpoint for real-time updates."""
from __future__ import annotations

import json
import logging
import time
import uuid

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from jose import JWTError

from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models.user import User
from app.repositories.notification_repo import NotificationRepository
from app.websocket.manager import manager

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Realtime"])

#: how long a socket may outlive its access token before it is force-closed
TOKEN_GRACE_SECONDS = 60


#: sockets authenticate with the same short-lived access token as the REST API
@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = Query(...)):
    """Clients connect with `?token=<jwt>`; the token is validated before the socket is accepted.

    Security model (reviewed for v1.1):
      * the JWT is verified *before* ``accept()`` - no unauthenticated socket ever exists
      * signature, type and expiry are all enforced by ``decode_token`` (``exp`` claim)
      * the account must still exist and be active, else 4403
      * while connected, every heartbeat re-checks the token deadline; once the access token has
        expired past a small grace period the socket is closed with 4401 and the client must
        refresh and reconnect (or re-authenticate in-band with ``{"action": "refresh", "token": ...}``)
      * the connection only receives events the service layer resolved for this user id
    """
    try:
        payload = decode_token(token)
        user_id = uuid.UUID(payload["sub"])
    except (JWTError, KeyError, ValueError):
        await websocket.close(code=4401)
        return
    expires_at = float(payload.get("exp") or 0)

    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user or not user.is_active:
            await websocket.close(code=4403)
            return
        user_name = user.full_name
        unread = NotificationRepository(db).unread_count(user.id)
    finally:
        db.close()

    await manager.connect(user_id, websocket)
    try:
        await websocket.send_text(
            json.dumps(
                {
                    "event": "connected",
                    "data": {"user_id": str(user_id), "user_name": user_name, "unread": unread},
                }
            )
        )
        while True:
            raw = await websocket.receive_text()
            try:
                message = json.loads(raw)
            except json.JSONDecodeError:
                continue
            action = message.get("action")
            if action == "ping":
                if expires_at and time.time() > expires_at + TOKEN_GRACE_SECONDS:
                    await websocket.send_text(
                        json.dumps({"event": "token_expired", "data": {"reconnect": True}})
                    )
                    await websocket.close(code=4401)
                    return
                await websocket.send_text(json.dumps({"event": "pong", "data": {}}))
            elif action == "refresh":
                # in-band re-authentication so a long-lived tab survives access-token rotation
                new_token = message.get("token") or ""
                try:
                    new_payload = decode_token(new_token)
                    if uuid.UUID(new_payload["sub"]) != user_id:
                        raise JWTError("token belongs to another user")
                except (JWTError, KeyError, ValueError):
                    await websocket.send_text(json.dumps({"event": "unauthorized", "data": {}}))
                    continue
                expires_at = float(new_payload.get("exp") or 0)
                await websocket.send_text(json.dumps({"event": "reauthenticated", "data": {}}))
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001
        logger.exception("websocket error")
    finally:
        await manager.disconnect(user_id, websocket)
