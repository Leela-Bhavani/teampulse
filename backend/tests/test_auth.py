from __future__ import annotations


def test_register_creates_admin_for_first_user(client):
    response = client.post(
        "/api/auth/register",
        json={
            "organization_name": "New Co",
            "email": "founder@newco.example.com",
            "full_name": "Founder One",
            "password": "Password@123",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["role"] == "ADMIN"
    assert body["access_token"]
    assert body["token_type"] == "bearer"


def test_register_rejects_weak_password(client):
    response = client.post(
        "/api/auth/register",
        json={
            "organization_name": "Weak Co",
            "email": "weak@newco.example.com",
            "full_name": "Weak User",
            "password": "password",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_register_rejects_duplicate_email(client, admin):
    response = client.post(
        "/api/auth/register",
        json={
            "email": "admin@acme.example.com",
            "full_name": "Clone",
            "password": "Password@123",
            "organization_name": "Other Co",
        },
    )
    assert response.status_code == 409


def test_login_and_me(client, admin):
    response = client.post("/api/auth/login", json={"email": "admin@acme.example.com", "password": "Password@123"})
    assert response.status_code == 200
    token = response.json()["access_token"]

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["email"] == "admin@acme.example.com"


def test_login_wrong_password(client, admin):
    response = client.post("/api/auth/login", json={"email": "admin@acme.example.com", "password": "WrongPass123"})
    assert response.status_code == 401
    assert "Incorrect" in response.json()["error"]["message"]


def test_protected_route_requires_token(client):
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer not-a-token"}).status_code == 401


def test_change_password_flow(client, developer):
    bad = client.post(
        "/api/auth/change-password",
        headers=developer["headers"],
        json={"current_password": "Wrong@123", "new_password": "NewPass@123"},
    )
    assert bad.status_code == 422

    ok = client.post(
        "/api/auth/change-password",
        headers=developer["headers"],
        json={"current_password": "Password@123", "new_password": "NewPass@123"},
    )
    assert ok.status_code == 200

    assert client.post(
        "/api/auth/login", json={"email": "dev@acme.example.com", "password": "NewPass@123"}
    ).status_code == 200


def test_deactivated_user_cannot_login(client, admin, developer):
    response = client.delete(f"/api/users/{developer['user']['id']}", headers=admin["headers"])
    assert response.status_code == 200
    login = client.post("/api/auth/login", json={"email": "dev@acme.example.com", "password": "Password@123"})
    assert login.status_code == 401
