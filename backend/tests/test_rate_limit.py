"""Authentication rate limiting (429 + Retry-After) and its audit trail."""
from __future__ import annotations

import pytest

from app.core.config import settings
from app.core.rate_limit import reset_rate_limits


@pytest.fixture()
def tight_limit(monkeypatch):
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_ATTEMPTS", 3)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_WINDOW_SECONDS", 60)
    reset_rate_limits()
    yield
    reset_rate_limits()


def test_login_is_rate_limited_after_repeated_failures(client, manager, tight_limit):
    payload = {"email": "pm@acme.example.com", "password": "wrong-password"}
    for _ in range(3):
        assert client.post("/api/auth/login", json=payload).status_code == 401

    blocked = client.post("/api/auth/login", json=payload)
    assert blocked.status_code == 429
    assert blocked.json()["error"]["code"] == "rate_limited"
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) > 0


def test_rate_limit_is_per_identity(client, manager, other_manager, tight_limit):
    for _ in range(3):
        client.post("/api/auth/login", json={"email": "pm@acme.example.com", "password": "nope"})
    # a different account is unaffected by the first bucket
    other = client.post("/api/auth/login", json={"email": "pm2@acme.example.com", "password": "Password@123"})
    assert other.status_code == 200


def test_successful_login_also_consumes_the_budget(client, manager, tight_limit):
    for _ in range(3):
        assert client.post(
            "/api/auth/login", json={"email": "pm@acme.example.com", "password": "Password@123"}
        ).status_code == 200
    assert client.post(
        "/api/auth/login", json={"email": "pm@acme.example.com", "password": "Password@123"}
    ).status_code == 429


def test_rate_limit_can_be_disabled(client, manager, monkeypatch):
    reset_rate_limits()
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    monkeypatch.setattr(settings, "AUTH_RATE_LIMIT_ATTEMPTS", 1)
    for _ in range(3):
        assert client.post(
            "/api/auth/login", json={"email": "pm@acme.example.com", "password": "Password@123"}
        ).status_code == 200
