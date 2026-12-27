"""Thread-safe event broker bridging sync service code to async WebSocket delivery.

Services run inside FastAPI's threadpool (sync endpoints), where no event loop is running.
`publish()` therefore marshals work onto the main event loop captured during app startup.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

from app.websocket.manager import manager

logger = logging.getLogger(__name__)


class EventBroker:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue | None = None
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._queue = asyncio.Queue(maxsize=10_000)
        self._task = asyncio.create_task(self._consumer(), name="teampulse-event-broker")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        self._loop = None

    async def _consumer(self) -> None:
        assert self._queue is not None
        while True:
            user_ids, event = await self._queue.get()
            try:
                if user_ids:
                    await manager.send_to_users(user_ids, event)
            except Exception:  # noqa: BLE001
                logger.exception("event delivery failed")
            finally:
                self._queue.task_done()

    def publish(self, user_ids: list, event: dict[str, Any]) -> None:
        """Publish an event to the given users. Safe to call from any thread."""
        if not user_ids or self._queue is None or self._loop is None:
            return
        ids = [str(u) for u in set(user_ids)]
        try:
            self._loop.call_soon_threadsafe(self._queue.put_nowait, (ids, event))
        except Exception:  # noqa: BLE001 - loop closed during shutdown
            logger.debug("dropping event, broker not running", exc_info=True)


broker = EventBroker()
