"""Observability & operations: health/readiness, request correlation, headers, audit access."""
from __future__ import annotations

import json
import logging

from app.core.logging import JsonFormatter, request_id_ctx, setup_logging
from app.core.request_context import init_error_monitoring


def test_health_endpoint_shape_is_preserved(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    # contract used by the existing frontend / deployment probes
    for key in ("status", "database", "websocket_connections", "version", "environment"):
        assert key in body
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["version"] == "1.1.0"


def test_readiness_reports_database_and_migrations(client):
    response = client.get("/api/ready")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "ready"
    assert body["checks"]["database"] == "ok"
    assert "migrations" in body["checks"]
    assert body["checks"]["websocket_manager"] == "ok"


def test_request_id_is_echoed_and_generated(client):
    supplied = client.get("/api/health", headers={"X-Request-ID": "trace-abc-123"})
    assert supplied.headers["X-Request-ID"] == "trace-abc-123"
    assert supplied.headers["X-Response-Time"].endswith("ms")

    generated = client.get("/api/health")
    assert len(generated.headers["X-Request-ID"]) == 32


def test_security_headers_are_present(client):
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


def test_json_formatter_emits_structured_records_without_secrets(capsys):
    setup_logging()
    logger = logging.getLogger("teampulse.test")
    token = request_id_ctx.set("req-42")
    try:
        logger.info("hello", extra={"user_id": "u-1", "status_code": 200})
    finally:
        request_id_ctx.reset(token)
    payload = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert payload["message"] == "hello"
    assert payload["request_id"] == "req-42"
    assert payload["status_code"] == 200
    assert payload["service"] == "teampulse-api"
    assert "password" not in json.dumps(payload).lower()


def test_log_formatter_handles_exceptions():
    import sys

    formatter = JsonFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        record = logging.LogRecord(
            "teampulse.test", logging.ERROR, __file__, 10, "failed", None, sys.exc_info()
        )
    payload = json.loads(formatter.format(record))
    assert payload["level"] == "ERROR"
    assert "ValueError: boom" in payload["exception"]


def test_sentry_initialisation_is_a_noop_without_dsn():
    from app.core.config import settings

    original = settings.SENTRY_DSN
    settings.SENTRY_DSN = ""
    try:
        init_error_monitoring()  # must not raise
    finally:
        settings.SENTRY_DSN = original


def test_security_audit_is_admin_only(client, manager, developer):
    assert client.get("/api/activity/security", headers=manager["headers"]).status_code == 403
    assert client.get("/api/activity/security", headers=developer["headers"]).status_code == 403
    admin_only = client.get("/api/activity/security", headers=manager["headers"], params={"page_size": 5})
    assert admin_only.status_code == 403


def test_authentication_events_are_audited(client, admin):
    client.post("/api/auth/login", json={"email": "admin@acme.example.com", "password": "wrong"})
    client.post("/api/auth/login", json={"email": "admin@acme.example.com", "password": "Password@123"})
    events = client.get("/api/activity/security", headers=admin["headers"], params={"page_size": 50}).json()
    types = [item["event_type"] for item in events["items"]]
    assert "LOGIN_FAILED" in types
    assert "LOGIN_SUCCEEDED" in types
    succeeded = next(item for item in events["items"] if item["event_type"] == "LOGIN_SUCCEEDED")
    assert succeeded["ip_address"]
    assert succeeded["request_id"]
