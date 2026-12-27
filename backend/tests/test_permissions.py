from __future__ import annotations

from datetime import date, timedelta


def test_developer_cannot_create_project(client, developer):
    response = client.post(
        "/api/projects",
        headers=developer["headers"],
        json={
            "key": "NOPE",
            "name": "Should not exist",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    assert response.status_code == 403


def test_developer_cannot_list_users(client, developer):
    assert client.get("/api/users", headers=developer["headers"]).status_code == 403


def test_admin_can_list_users(client, admin):
    response = client.get("/api/users", headers=admin["headers"])
    assert response.status_code == 200
    assert response.json()["total"] >= 1


def test_only_admin_can_create_user(client, manager, admin):
    payload = {
        "email": "newhire@acme.example.com",
        "full_name": "New Hire",
        "password": "Password@123",
        "role": "DEVELOPER",
    }
    assert client.post("/api/users", headers=manager["headers"], json=payload).status_code == 403
    assert client.post("/api/users", headers=admin["headers"], json=payload).status_code == 201


def test_developer_cannot_see_unrelated_project(client, manager, developer2, project):
    # developer2 is not a member of the project team
    response = client.get(f"/api/projects/{project['id']}", headers=developer2["headers"])
    assert response.status_code == 403


def test_manager_can_view_any_org_project(client, other_manager, project):
    response = client.get(f"/api/projects/{project['id']}", headers=other_manager["headers"])
    assert response.status_code == 200
    # ... but cannot modify a project they do not own
    patch = client.patch(
        f"/api/projects/{project['id']}", headers=other_manager["headers"], json={"name": "Hijacked"}
    )
    assert patch.status_code == 403


def test_team_leader_can_update_task_they_lead(client, leader, task):
    response = client.patch(
        f"/api/tasks/{task['id']}", headers=leader["headers"], json={"title": "Implement cart API v2"}
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Implement cart API v2"


def test_assignee_can_only_update_status_progress(client, developer, task):
    forbidden = client.patch(
        f"/api/tasks/{task['id']}", headers=developer["headers"], json={"title": "Renamed by dev"}
    )
    assert forbidden.status_code == 403

    ok = client.patch(
        f"/api/tasks/{task['id']}/progress", headers=developer["headers"], json={"progress": 40}
    )
    assert ok.status_code == 200
    assert ok.json()["progress"] == 40


def test_user_cannot_view_other_users_workload(client, developer, developer2):
    response = client.get(f"/api/users/{developer['user']['id']}/workload", headers=developer2["headers"])
    assert response.status_code == 403


def test_cross_organization_isolation(client, admin):
    # second organization with its own admin
    other = client.post(
        "/api/auth/register",
        json={
            "organization_name": "Rival Inc",
            "email": "boss@rival.example.com",
            "full_name": "Rival Boss",
            "password": "Password@123",
        },
    )
    assert other.status_code == 201
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}

    created = client.post(
        "/api/projects",
        headers=other_headers,
        json={
            "key": "RIVAL",
            "name": "Rival project",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=20)).isoformat(),
        },
    )
    assert created.status_code == 201

    # the first org's admin must not see the rival project
    listed = client.get("/api/projects", headers=admin["headers"]).json()
    assert all(item["key"] != "RIVAL" for item in listed["items"])
    response = client.get(f"/api/projects/{created.json()['id']}", headers=admin["headers"])
    assert response.status_code == 403
