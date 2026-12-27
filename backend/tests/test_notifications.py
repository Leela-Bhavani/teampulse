from __future__ import annotations


def test_notifications_are_scoped_per_user(client, manager, developer, developer2, project, team):
    from tests.conftest import make_task

    make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"], title="Assigned task")
    dev_notifications = client.get("/api/notifications", headers=developer["headers"]).json()
    other_notifications = client.get("/api/notifications", headers=developer2["headers"]).json()

    assert dev_notifications["total"] >= 1
    assert other_notifications["total"] == 0


def test_unread_count_and_mark_read(client, manager, developer, project, team):
    from tests.conftest import make_task

    make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"])
    count = client.get("/api/notifications/unread-count", headers=developer["headers"]).json()["unread"]
    assert count >= 1

    items = client.get("/api/notifications", headers=developer["headers"], params={"unread_only": True}).json()
    first = items["items"][0]
    assert client.post(f"/api/notifications/{first['id']}/read", headers=developer["headers"]).status_code == 200

    after = client.get("/api/notifications/unread-count", headers=developer["headers"]).json()["unread"]
    assert after == count - 1

    client.post("/api/notifications/read-all", headers=developer["headers"])
    assert client.get("/api/notifications/unread-count", headers=developer["headers"]).json()["unread"] == 0


def test_cannot_mark_another_users_notification(client, manager, developer, project, team):
    from tests.conftest import make_task

    make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"])
    notification = client.get("/api/notifications", headers=developer["headers"]).json()["items"][0]
    response = client.post(f"/api/notifications/{notification['id']}/read", headers=manager["headers"])
    assert response.status_code == 404


def test_task_completion_notifies_leadership(client, manager, leader, developer, task):
    client.patch(f"/api/tasks/{task['id']}/status", headers=developer["headers"], json={"status": "COMPLETED"})
    leader_notifications = client.get("/api/notifications", headers=leader["headers"]).json()
    assert any(n["type"] == "TASK_COMPLETED" for n in leader_notifications["items"])
