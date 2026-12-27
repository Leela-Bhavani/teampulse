"""Pytest fixtures: isolated PostgreSQL schema per session, transactional per test."""
from __future__ import annotations

import os
import uuid
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://postgres@127.0.0.1:5433/teampulse_test")
os.environ.setdefault("SECRET_KEY", "test-secret-key")
os.environ.setdefault("LOG_LEVEL", "WARNING")

from app.core.config import settings  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app as fastapi_app  # noqa: E402
from app.models.enums import Priority, ProjectStatus, TaskStatus, UserRole  # noqa: E402
import app.models  # noqa: F401,E402  (register metadata)

TEST_DATABASE_URL = os.environ["DATABASE_URL"]
engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, future=True)
TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False, expire_on_commit=False)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture(autouse=True)
def _clean_tables():
    """Truncate all tables between tests for isolation."""
    from app.core.rate_limit import reset_rate_limits

    reset_rate_limits()
    yield
    with engine.begin() as conn:
        tables = ", ".join(
            f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables)
        )
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    reset_rate_limits()


@pytest.fixture()
def client(db):
    def override_get_db():
        try:
            yield db
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = override_get_db
    with TestClient(fastapi_app) as c:
        yield c
    fastapi_app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Factories
# ---------------------------------------------------------------------------
def _register(client, email: str, name: str, role: str | None = None, password: str = "Password@123",
              org_name: str | None = "Acme Corp", org_slug: str | None = None):
    payload = {
        "email": email,
        "full_name": name,
        "password": password,
        "organization_name": org_name,
    }
    if role:
        payload["role"] = role
    if org_slug:
        payload["org_slug"] = org_slug
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def admin(client):
    data = _register(client, "admin@acme.example.com", "Ada Admin")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def manager(client, admin):
    data = _register(client, "pm@acme.example.com", "Paul Manager", role="PROJECT_MANAGER", org_name=None,
                     org_slug="acme-corp")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def other_manager(client, admin):
    data = _register(client, "pm2@acme.example.com", "Olivia Manager", role="PROJECT_MANAGER", org_name=None,
                     org_slug="acme-corp")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def leader(client, admin):
    data = _register(client, "lead@acme.example.com", "Lena Lead", role="TEAM_LEADER", org_name=None, org_slug="acme-corp")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def developer(client, admin):
    data = _register(client, "dev@acme.example.com", "Dev Dan", role="DEVELOPER", org_name=None, org_slug="acme-corp")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def developer2(client, admin):
    data = _register(client, "dev2@acme.example.com", "Dev Dana", role="DEVELOPER", org_name=None, org_slug="acme-corp")
    return {"token": data["access_token"], "user": data["user"], "headers": {"Authorization": f"Bearer {data['access_token']}"}}


@pytest.fixture()
def project(client, manager):
    response = client.post(
        "/api/projects",
        headers=manager["headers"],
        json={
            "key": "ACME",
            "name": "Acme Storefront",
            "description": "E-commerce storefront build",
            "start_date": (date.today() - timedelta(days=10)).isoformat(),
            "deadline": (date.today() + timedelta(days=30)).isoformat(),
            "priority": "HIGH",
            "status": "ACTIVE",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def team(client, manager, project, leader, developer):
    response = client.post(
        "/api/teams",
        headers=manager["headers"],
        json={
            "project_id": project["id"],
            "name": "Backend Squad",
            "description": "API services",
            "leader_id": leader["user"]["id"],
            "member_ids": [developer["user"]["id"]],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def make_task(client, headers, project, team, **overrides):
    payload = {
        "project_id": project["id"],
        "team_id": team["id"] if team else None,
        "title": "Implement cart API",
        "description": "Cart persistence",
        "start_date": (date.today() - timedelta(days=2)).isoformat(),
        "due_date": (date.today() + timedelta(days=5)).isoformat(),
        "priority": "HIGH",
        "estimated_hours": 12,
    }
    payload.update(overrides)
    response = client.post("/api/tasks", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    return response.json()


@pytest.fixture()
def task(client, manager, project, team, developer):
    return make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"])
