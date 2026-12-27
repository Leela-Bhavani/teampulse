"""Refresh-token rotation, revocation and reuse detection."""
from __future__ import annotations

from app.core.rate_limit import reset_rate_limits
from app.models.security import RefreshToken


def _login(client, email="pm@acme.example.com", password="Password@123"):
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()


def test_login_returns_rotating_credentials(client, manager):
    data = _login(client)
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["refresh_expires_in"] > 0
    # the access token lifetime is short; refresh is what keeps a session alive
    assert data["expires_in"] <= 3600


def test_refresh_rotates_the_token_and_invalidates_the_old_one(client, manager):
    first = _login(client)
    refreshed = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert refreshed.status_code == 200, refreshed.text
    second = refreshed.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert second["access_token"] != first["access_token"]

    # the access token from the refresh works
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {second['access_token']}"})
    assert me.status_code == 200

    # replaying the rotated token is treated as theft and revokes the whole family
    replay = client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    assert replay.status_code == 401
    assert "already been used" in replay.json()["error"]["message"]

    # ... which also kills the token issued moments ago
    after = client.post("/api/auth/refresh", json={"refresh_token": second["refresh_token"]})
    assert after.status_code == 401


def test_reuse_detection_writes_a_critical_security_event(client, admin, manager):
    reset_rate_limits()
    first = _login(client)
    client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})
    client.post("/api/auth/refresh", json={"refresh_token": first["refresh_token"]})

    events = client.get("/api/activity/security", headers=admin["headers"], params={"page_size": 100})
    assert events.status_code == 200, events.text
    types = [item["event_type"] for item in events.json()["items"]]
    assert "REFRESH_REUSE_DETECTED" in types
    critical = [i for i in events.json()["items"] if i["event_type"] == "REFRESH_REUSE_DETECTED"]
    assert critical[0]["severity"] == "CRITICAL"
    assert critical[0]["ip_address"]


def test_refresh_rejects_unknown_and_expired_tokens(client, manager, db):
    assert client.post("/api/auth/refresh", json={"refresh_token": "x" * 40}).status_code == 401

    from app.core.crypto import hash_token

    data = _login(client)
    record = (
        db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(data["refresh_token"])).first()
    )
    assert record is not None
    from datetime import datetime, timedelta, timezone

    record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db.commit()
    expired = client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]})
    assert expired.status_code == 401
    assert "expired" in expired.json()["error"]["message"].lower()


def test_logout_revokes_the_presented_session(client, manager):
    data = _login(client)
    out = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {data['access_token']}"},
        json={"refresh_token": data["refresh_token"]},
    )
    assert out.status_code == 200
    assert client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]}).status_code == 401


def test_session_listing_and_single_session_revocation(client, manager):
    first = _login(client)
    reset_rate_limits()
    _login(client)

    sessions = client.get("/api/auth/sessions", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert sessions.status_code == 200
    total_before = sessions.json()["total"]
    assert total_before >= 2  # registration session + two logins

    target = sessions.json()["items"][0]["id"]
    revoked = client.delete(
        f"/api/auth/sessions/{target}", headers={"Authorization": f"Bearer {first['access_token']}"}
    )
    assert revoked.status_code == 200
    remaining = client.get("/api/auth/sessions", headers={"Authorization": f"Bearer {first['access_token']}"})
    assert remaining.json()["total"] == total_before - 1


def test_change_password_signs_out_other_sessions(client, manager):
    data = _login(client)
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"current_password": "Password@123", "new_password": "NewPass@123"},
    )
    assert changed.status_code == 200, changed.text
    # the old refresh token is dead
    assert client.post("/api/auth/refresh", json={"refresh_token": data["refresh_token"]}).status_code == 401
    # and the new password works
    reset_rate_limits()
    assert client.post("/api/auth/login", json={"email": "pm@acme.example.com", "password": "NewPass@123"}).status_code == 200


def test_refresh_tokens_are_stored_hashed(client, manager, db):
    from app.core.crypto import hash_token

    data = _login(client)
    record = (
        db.query(RefreshToken).filter(RefreshToken.token_hash == hash_token(data["refresh_token"])).first()
    )
    assert record is not None
    assert record.token_hash != data["refresh_token"]
    assert len(record.token_hash) == 64  # sha256 hex
