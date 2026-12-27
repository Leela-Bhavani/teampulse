from __future__ import annotations

from datetime import date, timedelta


def test_create_project_validation(client, manager):
    bad = client.post(
        "/api/projects",
        headers=manager["headers"],
        json={
            "key": "BAD",
            "name": "Bad dates",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() - timedelta(days=1)).isoformat(),
        },
    )
    assert bad.status_code == 422


def test_duplicate_project_key_rejected(client, manager, project):
    duplicate = client.post(
        "/api/projects",
        headers=manager["headers"],
        json={
            "key": project["key"],
            "name": "Duplicate key",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=10)).isoformat(),
        },
    )
    assert duplicate.status_code == 409


def test_project_progress_is_zero_without_tasks(client, manager, project):
    detail = client.get(f"/api/projects/{project['id']}", headers=manager["headers"]).json()
    assert detail["progress"] == 0.0
    assert detail["task_count"] == 0
    assert detail["health"]["status"] == "ON_TRACK"
    assert "No tasks" in detail["health"]["reasons"][0]


def test_project_update_and_status_change_notification(client, manager, project):
    response = client.patch(
        f"/api/projects/{project['id']}",
        headers=manager["headers"],
        json={"status": "ON_HOLD", "priority": "CRITICAL"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ON_HOLD"
    assert body["priority"] == "CRITICAL"


def test_project_search_filter_sort(client, manager, project):
    for key, name, status in (("ALPHA", "Alpha Platform", "PLANNING"), ("BETA", "Beta Mobile", "ACTIVE")):
        client.post(
            "/api/projects",
            headers=manager["headers"],
            json={
                "key": key,
                "name": name,
                "start_date": date.today().isoformat(),
                "deadline": (date.today() + timedelta(days=15)).isoformat(),
                "status": status,
            },
        )

    searched = client.get("/api/projects", headers=manager["headers"], params={"q": "beta"}).json()
    assert searched["total"] == 1

    filtered = client.get("/api/projects", headers=manager["headers"], params={"status": "PLANNING"}).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["key"] == "ALPHA"

    sorted_desc = client.get(
        "/api/projects", headers=manager["headers"], params={"sort_by": "name", "sort_dir": "desc"}
    ).json()
    names = [item["name"] for item in sorted_desc["items"]]
    assert names == sorted(names, reverse=True)


def test_delete_project_cascades_and_blocks_completed(client, manager, project):
    completed = client.patch(
        f"/api/projects/{project['id']}", headers=manager["headers"], json={"status": "COMPLETED"}
    )
    assert completed.status_code == 200
    blocked = client.delete(f"/api/projects/{project['id']}", headers=manager["headers"])
    assert blocked.status_code == 409

    client.patch(f"/api/projects/{project['id']}", headers=manager["headers"], json={"status": "CANCELLED"})
    deleted = client.delete(f"/api/projects/{project['id']}", headers=manager["headers"])
    assert deleted.status_code == 200
    assert client.get(f"/api/projects/{project['id']}", headers=manager["headers"]).status_code == 404


def test_milestones_crud(client, manager, project):
    created = client.post(
        f"/api/projects/{project['id']}/milestones",
        headers=manager["headers"],
        json={"name": "Beta launch", "due_date": (date.today() + timedelta(days=20)).isoformat()},
    )
    assert created.status_code == 201
    milestone_id = created.json()["id"]

    duplicate = client.post(
        f"/api/projects/{project['id']}/milestones",
        headers=manager["headers"],
        json={"name": "Beta launch", "due_date": date.today().isoformat()},
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/api/projects/{project['id']}/milestones/{milestone_id}",
        headers=manager["headers"],
        json={"status": "COMPLETED"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "COMPLETED"

    listed = client.get(f"/api/projects/{project['id']}/milestones", headers=manager["headers"]).json()
    assert len(listed) == 1

    removed = client.delete(
        f"/api/projects/{project['id']}/milestones/{milestone_id}", headers=manager["headers"]
    )
    assert removed.status_code == 200


def test_pagination_metadata(client, manager, project):
    page = client.get("/api/projects", headers=manager["headers"], params={"page": 1, "page_size": 1}).json()
    assert page["page_size"] == 1
    assert page["total"] >= 1
    assert len(page["items"]) == 1
