"""Sprint lifecycle, backlog, progress, burndown and velocity."""
from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import make_task


def _sprint_payload(**overrides):
    payload = {
        "name": "Sprint 12",
        "goal": "Ship the checkout flow",
        "start_date": (date.today() - timedelta(days=2)).isoformat(),
        "end_date": (date.today() + timedelta(days=5)).isoformat(),
        "capacity_hours": 320,
    }
    payload.update(overrides)
    return payload


def create_sprint(client, headers, project, **overrides):
    response = client.post(
        "/api/sprints", headers=headers, params={"project_id": project["id"]}, json=_sprint_payload(**overrides)
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_and_list_sprints(client, manager, project):
    sprint = create_sprint(client, manager["headers"], project)
    assert sprint["status"] == "PLANNED"
    assert sprint["name"] == "Sprint 12"
    listed = client.get("/api/sprints", headers=manager["headers"], params={"project_id": project["id"]})
    assert listed.status_code == 200
    assert len(listed.json()) == 1


def test_sprint_validation_rules(client, manager, project):
    # duplicate name in the same project
    create_sprint(client, manager["headers"], project)
    duplicate = client.post(
        "/api/sprints",
        headers=manager["headers"],
        params={"project_id": project["id"]},
        json=_sprint_payload(),
    )
    assert duplicate.status_code == 409
    # end before start is rejected by the schema
    bad = client.post(
        "/api/sprints",
        headers=manager["headers"],
        params={"project_id": project["id"]},
        json=_sprint_payload(
            name="Bad dates",
            start_date=(date.today() + timedelta(days=5)).isoformat(),
            end_date=date.today().isoformat(),
        ),
    )
    assert bad.status_code == 422


def test_backlog_then_assign_tasks(client, manager, project, team, developer):
    task_a = make_task(client, manager["headers"], project, team, title="Cart persistence", weight=2)
    task_b = make_task(client, manager["headers"], project, team, title="Cart totals", weight=1)
    sprint = create_sprint(client, manager["headers"], project)

    backlog = client.get(f"/api/sprints/backlog/{project['id']}", headers=manager["headers"])
    assert backlog.status_code == 200
    assert backlog.json()["total"] == 2
    assert backlog.json()["total_points"] == 3.0

    assigned = client.post(
        f"/api/sprints/{sprint['id']}/tasks",
        headers=manager["headers"],
        json={"task_ids": [task_a["id"], task_b["id"]]},
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["moved"] == 2
    assert assigned.json()["sprint"]["total_points"] == 3.0

    # the backlog is now empty
    after = client.get(f"/api/sprints/backlog/{project['id']}", headers=manager["headers"])
    assert after.json()["total"] == 0


def test_activation_snapshots_committed_points_and_is_unique(client, manager, project, team):
    task = make_task(client, manager["headers"], project, team, weight=3)
    first = create_sprint(client, manager["headers"], project)
    second = create_sprint(client, manager["headers"], project, name="Sprint 13")

    # a sprint cannot start empty
    empty = client.post(f"/api/sprints/{second['id']}/activate", headers=manager["headers"])
    assert empty.status_code == 422

    client.post(f"/api/sprints/{first['id']}/tasks", headers=manager["headers"], json={"task_ids": [task["id"]]})
    activated = client.post(f"/api/sprints/{first['id']}/activate", headers=manager["headers"])
    assert activated.status_code == 200, activated.text
    assert activated.json()["status"] == "ACTIVE"
    assert activated.json()["committed_points"] == 3.0

    # only one active sprint per project
    client.post(f"/api/sprints/{second['id']}/tasks", headers=manager["headers"], json={"task_ids": [task["id"]]})
    conflict = client.post(f"/api/sprints/{second['id']}/activate", headers=manager["headers"])
    assert conflict.status_code == 409


def test_sprint_progress_and_burndown_track_completed_work(client, manager, project, team):
    task_a = make_task(client, manager["headers"], project, team, weight=2, title="Search filters")
    task_b = make_task(client, manager["headers"], project, team, weight=2, title="Filter chips")
    sprint = create_sprint(client, manager["headers"], project)
    client.post(
        f"/api/sprints/{sprint['id']}/tasks",
        headers=manager["headers"],
        json={"task_ids": [task_a["id"], task_b["id"]]},
    )
    client.post(f"/api/sprints/{sprint['id']}/activate", headers=manager["headers"])

    before = client.get(f"/api/sprints/{sprint['id']}", headers=manager["headers"]).json()
    assert before["progress"] == 0.0
    assert before["remaining_points"] == 4.0

    client.patch(
        f"/api/tasks/{task_a['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"}
    )

    after = client.get(f"/api/sprints/{sprint['id']}", headers=manager["headers"]).json()
    assert after["completed_points"] == 2.0
    assert after["remaining_points"] == 2.0
    assert after["progress"] == 50.0
    assert after["completed_task_count"] == 1

    burndown = after["burndown"]
    assert burndown["total_points"] == 4.0
    assert len(burndown["points"]) >= 1
    last = burndown["points"][-1]
    assert last["remaining_points"] == 2.0
    # ideal line decreases monotonically from the total
    ideal = [point["ideal_points"] for point in burndown["points"]]
    assert ideal == sorted(ideal, reverse=True)
    assert burndown["on_track"] in (True, False)


def test_complete_sprint_returns_unfinished_work_to_backlog(client, manager, project, team, developer):
    done = make_task(client, manager["headers"], project, team, weight=1, title="Done task")
    pending = make_task(client, manager["headers"], project, team, weight=2, title="Pending task")
    sprint = create_sprint(client, manager["headers"], project)
    client.post(
        f"/api/sprints/{sprint['id']}/tasks",
        headers=manager["headers"],
        json={"task_ids": [done["id"], pending["id"]]},
    )
    client.post(f"/api/sprints/{sprint['id']}/activate", headers=manager["headers"])
    client.patch(f"/api/tasks/{done['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})

    result = client.post(f"/api/sprints/{sprint['id']}/complete", headers=manager["headers"])
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["sprint"]["status"] == "COMPLETED"
    assert body["completed_tasks"] == 1
    assert body["carried_over_tasks"] == 1
    assert body["carried_over_points"] == 2.0

    # unfinished work is *not* completed silently - it goes back to the backlog
    pending_after = client.get(f"/api/tasks/{pending['id']}", headers=manager["headers"]).json()
    assert pending_after["status"] != "COMPLETED"
    backlog = client.get(f"/api/sprints/backlog/{project['id']}", headers=manager["headers"]).json()
    assert any(task["id"] == pending["id"] for task in backlog["tasks"])

    # completing twice is rejected
    again = client.post(f"/api/sprints/{sprint['id']}/complete", headers=manager["headers"])
    assert again.status_code == 409
    # completed sprints are immutable
    assert (
        client.patch(
            f"/api/sprints/{sprint['id']}", headers=manager["headers"], json={"name": "Renamed"}
        ).status_code
        == 409
    )


def test_velocity_summarises_finished_sprints(client, manager, project, team):
    first = create_sprint(client, manager["headers"], project, name="Sprint 1")
    task = make_task(client, manager["headers"], project, team, weight=4)
    client.post(f"/api/sprints/{first['id']}/tasks", headers=manager["headers"], json={"task_ids": [task["id"]]})
    client.post(f"/api/sprints/{first['id']}/activate", headers=manager["headers"])
    client.patch(f"/api/tasks/{task['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    client.post(f"/api/sprints/{first['id']}/complete", headers=manager["headers"])

    velocity = client.get(f"/api/sprints/velocity/{project['id']}", headers=manager["headers"])
    assert velocity.status_code == 200
    data = velocity.json()
    assert data["completed_sprints"] == 1
    assert data["sprints"][0]["committed_points"] == 4.0
    assert data["sprints"][0]["completed_points"] == 4.0
    assert data["sprints"][0]["completion_rate"] == 100.0


def test_delete_active_sprint_is_blocked_but_planned_is_allowed(client, manager, project, team):
    task = make_task(client, manager["headers"], project, team)
    active = create_sprint(client, manager["headers"], project)
    client.post(f"/api/sprints/{active['id']}/tasks", headers=manager["headers"], json={"task_ids": [task["id"]]})
    client.post(f"/api/sprints/{active['id']}/activate", headers=manager["headers"])
    assert client.delete(f"/api/sprints/{active['id']}", headers=manager["headers"]).status_code == 409

    planned = create_sprint(client, manager["headers"], project, name="Sprint 2")
    removed = client.delete(f"/api/sprints/{planned['id']}", headers=manager["headers"])
    assert removed.status_code == 200


def test_sprint_permissions_are_enforced(client, manager, project, team, developer):
    sprint = create_sprint(client, manager["headers"], project)
    # developers cannot plan
    assert (
        client.post(
            "/api/sprints",
            headers=developer["headers"],
            params={"project_id": project["id"]},
            json=_sprint_payload(name="Dev sprint"),
        ).status_code
        == 403
    )
    task = make_task(client, manager["headers"], project, team)
    response = client.post(
        f"/api/sprints/{sprint['id']}/tasks",
        headers=developer["headers"],
        json={"task_ids": [task["id"]]},
    )
    assert response.status_code == 403
    # but they can read the board
    assert client.get(f"/api/sprints/{sprint['id']}", headers=developer["headers"]).status_code == 200


def test_task_outside_project_cannot_join_sprint(client, manager, other_manager, project, team):
    sprint = create_sprint(client, manager["headers"], project)
    other_project = client.post(
        "/api/projects",
        headers=other_manager["headers"],
        json={
            "key": "OTHER",
            "name": "Other project",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=20)).isoformat(),
        },
    ).json()
    foreign_task = make_task(client, other_manager["headers"], other_project, None, title="Foreign task")
    response = client.post(
        f"/api/sprints/{sprint['id']}/tasks",
        headers=manager["headers"],
        json={"task_ids": [foreign_task["id"]]},
    )
    assert response.status_code in (403, 422)
