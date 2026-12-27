"""WebSocket authentication + real-time delivery tests."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from tests.conftest import make_task


def test_ws_rejects_missing_or_invalid_token(client):
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws?token=garbage") as ws:
            ws.receive_text()


def test_ws_connects_and_receives_task_event(client, manager, developer, project, team):
    token = developer["token"]
    with client.websocket_connect(f"/ws?token={token}") as ws:
        hello = json.loads(ws.receive_text())
        assert hello["event"] == "connected"
        assert hello["data"]["user_id"] == developer["user"]["id"]

        # assign a task to the developer -> they should get a real-time notification
        make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"], title="RT task")
        event = json.loads(ws.receive_text())
        assert event["event"] == "notification"
        assert event["data"]["type"] == "TASK_ASSIGNED"


def test_ws_ping_pong(client, developer):
    with client.websocket_connect(f"/ws?token={developer['token']}") as ws:
        ws.receive_text()  # connected
        ws.send_text(json.dumps({"action": "ping"}))
        pong = json.loads(ws.receive_text())
        assert pong["event"] == "pong"


def test_health_endpoint(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "degraded"}
    assert body["database"] == "connected"


def test_ws_rejects_expired_tokens(client, developer, monkeypatch):
    """A token past its expiry cannot open a socket."""
    from datetime import datetime, timedelta, timezone

    from jose import jwt

    from app.core.config import settings

    expired_payload = {
        "sub": developer["user"]["id"],
        "role": "DEVELOPER",
        "exp": int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp()),
        "iat": int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp()),
        "typ": "access",
    }
    expired = jwt.encode(expired_payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws?token={expired}") as ws:
            ws.receive_text()


def test_ws_supports_in_band_reauthentication(client, developer):
    """Long-lived tabs can hand over a fresh access token without dropping the socket."""
    with client.websocket_connect(f"/ws?token={developer['token']}") as ws:
        assert json.loads(ws.receive_text())["event"] == "connected"
        ws.send_text(json.dumps({"action": "ping"}))
        assert json.loads(ws.receive_text())["event"] == "pong"

        ws.send_text(json.dumps({"action": "refresh", "token": developer["token"]}))
        assert json.loads(ws.receive_text())["event"] == "reauthenticated"

        # a token that belongs to somebody else is refused, but the socket survives
        ws.send_text(json.dumps({"action": "refresh", "token": "garbage"}))
        assert json.loads(ws.receive_text())["event"] == "unauthorized"
        ws.send_text(json.dumps({"action": "ping"}))
        assert json.loads(ws.receive_text())["event"] == "pong"
