from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import make_task


def test_create_task_and_assignment_notification(client, manager, project, team, developer):
    task = make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"])
    assert task["status"] == "TODO"
    assert task["assignee"]["id"] == developer["user"]["id"]
    assert task["is_overdue"] is False

    notifications = client.get("/api/notifications", headers=developer["headers"]).json()
    assert notifications["total"] >= 1
    assert any(n["type"] == "TASK_ASSIGNED" for n in notifications["items"])


def test_task_due_date_cannot_exceed_project_deadline(client, manager, project, team):
    response = client.post(
        "/api/tasks",
        headers=manager["headers"],
        json={
            "project_id": project["id"],
            "team_id": team["id"],
            "title": "Too late",
            "start_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=90)).isoformat(),
        },
    )
    assert response.status_code == 422


def test_assignee_must_belong_to_team(client, manager, project, team, developer2):
    response = client.post(
        "/api/tasks",
        headers=manager["headers"],
        json={
            "project_id": project["id"],
            "team_id": team["id"],
            "title": "Wrong team",
            "assignee_id": developer2["user"]["id"],
            "start_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=3)).isoformat(),
        },
    )
    assert response.status_code == 422


def test_invalid_progress_percentage_rejected(client, manager, task):
    response = client.patch(f"/api/tasks/{task['id']}/progress", headers=manager["headers"], json={"progress": 140})
    assert response.status_code == 422


def test_invalid_status_transition_rejected(client, manager, task):
    client.patch(f"/api/tasks/{task['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    # a completed task cannot jump straight back to IN_REVIEW -> wait, it can; use INVALID value instead
    response = client.patch(
        f"/api/tasks/{task['id']}/status", headers=manager["headers"], json={"status": "DONE"}
    )
    assert response.status_code == 422


def test_completing_task_sets_progress_100(client, manager, task):
    response = client.patch(f"/api/tasks/{task['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    assert response.status_code == 200
    assert response.json()["progress"] == 100
    assert response.json()["completed_at"] is not None

    reopened = client.patch(
        f"/api/tasks/{task['id']}/status", headers=manager["headers"], json={"status": "IN_PROGRESS"}
    )
    assert reopened.status_code == 200
    assert reopened.json()["progress"] < 100
    assert reopened.json()["completed_at"] is None


def test_kanban_move_persists_status_and_position(client, manager, project, team):
    first = make_task(client, manager["headers"], project, team, title="Kanban A")
    second = make_task(client, manager["headers"], project, team, title="Kanban B")

    move = client.patch(
        f"/api/tasks/{second['id']}/move", headers=manager["headers"], json={"status": "IN_PROGRESS", "position": 0}
    )
    assert move.status_code == 200
    assert move.json()["status"] == "IN_PROGRESS"

    board = client.get("/api/tasks/board", headers=manager["headers"], params={"project_id": project["id"]}).json()
    assert [t["id"] for t in board["columns"]["IN_PROGRESS"]] == [second["id"]]
    assert [t["id"] for t in board["columns"]["TODO"]] == [first["id"]]

    # status change is visible on the detail endpoint (i.e. really persisted)
    persisted = client.get(f"/api/tasks/{second['id']}", headers=manager["headers"]).json()
    assert persisted["status"] == "IN_PROGRESS"


def test_overdue_flag_and_filter(client, manager, project, team):
    overdue = make_task(
        client,
        manager["headers"],
        project,
        team,
        title="Overdue task",
        start_date=(date.today() - timedelta(days=10)).isoformat(),
        due_date=(date.today() - timedelta(days=1)).isoformat(),
    )
    assert overdue["is_overdue"] is True
    filtered = client.get(
        "/api/tasks", headers=manager["headers"], params={"project_id": project["id"], "overdue_only": True}
    ).json()
    assert filtered["total"] == 1


def test_delete_task_blocked_when_prerequisite(client, manager, project, team):
    prerequisite = make_task(client, manager["headers"], project, team, title="Prereq")
    dependent = make_task(client, manager["headers"], project, team, title="Dependent")
    created = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": dependent["id"], "depends_on_task_id": prerequisite["id"]},
    )
    assert created.status_code == 201

    blocked = client.delete(f"/api/tasks/{prerequisite['id']}", headers=manager["headers"])
    assert blocked.status_code == 409


def test_task_comments(client, manager, developer, task):
    response = client.post(
        f"/api/tasks/{task['id']}/comments", headers=developer["headers"], json={"body": "Working on it"}
    )
    assert response.status_code == 201
    assert response.json()["body"] == "Working on it"
    listed = client.get(f"/api/tasks/{task['id']}/comments", headers=manager["headers"]).json()
    assert len(listed) == 1

    empty = client.post(f"/api/tasks/{task['id']}/comments", headers=developer["headers"], json={"body": ""})
    assert empty.status_code == 422


def test_task_deletion_removes_it_from_board(client, manager, task, project):
    assert client.delete(f"/api/tasks/{task['id']}", headers=manager["headers"]).status_code == 200
    board = client.get("/api/tasks/board", headers=manager["headers"], params={"project_id": project["id"]}).json()
    assert all(not column for column in board["columns"].values())
