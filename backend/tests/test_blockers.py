from __future__ import annotations


def test_report_blocker_notifies_leaders_and_manager(client, manager, leader, project, task):
    response = client.post(
        "/api/blockers",
        headers=leader["headers"],
        json={
            "project_id": project["id"],
            "task_id": task["id"],
            "title": "Payment sandbox down",
            "description": "Provider sandbox rejects callbacks",
            "severity": "CRITICAL",
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "OPEN"
    assert body["severity"] == "CRITICAL"

    manager_notifications = client.get("/api/notifications", headers=manager["headers"]).json()
    assert any(n["type"] == "BLOCKER_REPORTED" for n in manager_notifications["items"])


def test_blocker_linked_to_foreign_task_rejected(client, manager, other_manager, project, task):
    foreign_project = client.post(
        "/api/projects",
        headers=other_manager["headers"],
        json={
            "key": "FOREIGN",
            "name": "Foreign project",
            "start_date": project["start_date"],
            "deadline": project["deadline"],
        },
    ).json()
    response = client.post(
        "/api/blockers",
        headers=other_manager["headers"],
        json={"project_id": foreign_project["id"], "task_id": task["id"], "title": "Mismatch"},
    )
    assert response.status_code == 422


def test_resolve_blocker_flow(client, manager, project, task):
    created = client.post(
        "/api/blockers",
        headers=manager["headers"],
        json={"project_id": project["id"], "task_id": task["id"], "title": "CI pipeline red", "severity": "HIGH"},
    ).json()

    investigating = client.patch(
        f"/api/blockers/{created['id']}", headers=manager["headers"], json={"status": "INVESTIGATING"}
    )
    assert investigating.status_code == 200
    assert investigating.json()["status"] == "INVESTIGATING"

    resolved = client.patch(
        f"/api/blockers/{created['id']}", headers=manager["headers"], json={"status": "RESOLVED"}
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved_by"]["id"] == manager["user"]["id"]
    assert resolved.json()["resolved_at"] is not None


def test_blocker_comments_and_filtering(client, manager, project, task):
    created = client.post(
        "/api/blockers",
        headers=manager["headers"],
        json={"project_id": project["id"], "title": "Design tokens missing", "severity": "MEDIUM"},
    ).json()
    comment = client.post(
        f"/api/blockers/{created['id']}/comments", headers=manager["headers"], json={"body": "Escalated to design"}
    )
    assert comment.status_code == 201
    listed = client.get(f"/api/blockers/{created['id']}/comments", headers=manager["headers"]).json()
    assert len(listed) == 1

    open_only = client.get(
        "/api/blockers", headers=manager["headers"], params={"project_id": project["id"], "open_only": True}
    ).json()
    assert open_only["total"] == 1

    client.patch(f"/api/blockers/{created['id']}", headers=manager["headers"], json={"status": "RESOLVED"})
    open_after = client.get(
        "/api/blockers", headers=manager["headers"], params={"project_id": project["id"], "open_only": True}
    ).json()
    assert open_after["total"] == 0


def test_critical_blocker_affects_health(client, manager, project, team):
    from datetime import date, timedelta
    from tests.conftest import make_task

    make_task(client, manager["headers"], project, team, title="Feature work")
    before = client.get(f"/api/projects/{project['id']}/health", headers=manager["headers"]).json()
    client.post(
        "/api/blockers",
        headers=manager["headers"],
        json={"project_id": project["id"], "title": "Blocked supplier", "severity": "CRITICAL"},
    )
    after = client.get(f"/api/projects/{project['id']}/health", headers=manager["headers"]).json()
    assert after["score"] < before["score"]
    assert any("critical blocker" in reason for reason in after["reasons"])
