"""In-process WebSocket connection registry.

Each authenticated user may hold several sockets (multiple tabs/devices). Events are
addressed to *user ids*; the connection manager fans them out. Authorization is resolved
before publish time by the service layer, so a socket can never receive events for data the
user is not allowed to see.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[str(user_id)].add(websocket)
        logger.info("ws connected user=%s total=%s", user_id, self.online_count())

    async def disconnect(self, user_id: uuid.UUID, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self._connections.get(str(user_id))
            if sockets:
                sockets.discard(websocket)
                if not sockets:
                    self._connections.pop(str(user_id), None)

    def online_count(self) -> int:
        return sum(len(s) for s in self._connections.values())

    def is_online(self, user_id: uuid.UUID) -> bool:
        return bool(self._connections.get(str(user_id)))

    async def send_to_users(self, user_ids: list[str], event: dict[str, Any]) -> None:
        payload = json.dumps(event, default=str)
        for user_id in user_ids:
            for socket in list(self._connections.get(str(user_id), set())):
                try:
                    await socket.send_text(payload)
                except Exception:  # noqa: BLE001 - socket already gone
                    await self.disconnect(uuid.UUID(str(user_id)), socket)


manager = ConnectionManager()
