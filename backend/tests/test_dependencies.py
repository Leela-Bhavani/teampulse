from __future__ import annotations

import uuid

from tests.conftest import make_task


def test_self_dependency_rejected(client, manager, task):
    response = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": task["id"], "depends_on_task_id": task["id"]},
    )
    assert response.status_code == 422


def test_duplicate_dependency_rejected(client, manager, project, team):
    a = make_task(client, manager["headers"], project, team, title="Task A")
    b = make_task(client, manager["headers"], project, team, title="Task B")
    payload = {"task_id": a["id"], "depends_on_task_id": b["id"]}
    assert client.post("/api/dependencies", headers=manager["headers"], json=payload).status_code == 201
    assert client.post("/api/dependencies", headers=manager["headers"], json=payload).status_code == 409


def test_direct_cycle_prevented(client, manager, project, team):
    a = make_task(client, manager["headers"], project, team, title="Task A")
    b = make_task(client, manager["headers"], project, team, title="Task B")
    first = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": a["id"], "depends_on_task_id": b["id"]},
    )
    assert first.status_code == 201

    cycle = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": b["id"], "depends_on_task_id": a["id"]},
    )
    assert cycle.status_code == 409
    assert cycle.json()["error"]["code"] == "dependency_cycle"


def test_indirect_cycle_prevented(client, manager, project, team):
    a = make_task(client, manager["headers"], project, team, title="Task A")
    b = make_task(client, manager["headers"], project, team, title="Task B")
    c = make_task(client, manager["headers"], project, team, title="Task C")
    for task, prerequisite in ((a, b), (b, c)):
        assert client.post(
            "/api/dependencies",
            headers=manager["headers"],
            json={"task_id": task["id"], "depends_on_task_id": prerequisite["id"]},
        ).status_code == 201

    cycle = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": c["id"], "depends_on_task_id": a["id"]},
    )
    assert cycle.status_code == 409


def test_cross_project_dependency_rejected(client, manager, project, team, developer):
    a = make_task(client, manager["headers"], project, team, title="In project 1")
    other_project = client.post(
        "/api/projects",
        headers=manager["headers"],
        json={
            "key": "OTHER",
            "name": "Other project",
            "start_date": project["start_date"],
            "deadline": project["deadline"],
        },
    ).json()
    b = make_task(client, manager["headers"], other_project, None, title="In project 2")

    response = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": a["id"], "depends_on_task_id": b["id"]},
    )
    assert response.status_code == 422


def test_dependency_graph_and_blocked_state(client, manager, project, team):
    api = make_task(client, manager["headers"], project, team, title="Auth API")
    ui = make_task(client, manager["headers"], project, team, title="Auth UI")
    created = client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": ui["id"], "depends_on_task_id": api["id"]},
    ).json()

    graph = client.get(f"/api/tasks/{ui['id']}/dependencies", headers=manager["headers"]).json()
    assert graph["is_blocked"] is True
    assert graph["prerequisites"][0]["depends_on_title"] == "Auth API"

    reverse = client.get(f"/api/tasks/{api['id']}/dependencies", headers=manager["headers"]).json()
    assert reverse["dependents"][0]["task_title"] == "Auth UI"

    # completing the prerequisite unblocks the dependent task
    client.patch(f"/api/tasks/{api['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    graph = client.get(f"/api/tasks/{ui['id']}/dependencies", headers=manager["headers"]).json()
    assert graph["is_blocked"] is False

    removed = client.delete(
        f"/api/dependencies/{created['id']}",
        headers=manager["headers"],
        params={"task_id": ui["id"]},
    )
    assert removed.status_code == 200


def test_delayed_prerequisite_flagged(client, manager, project, team):
    from datetime import date, timedelta

    late = make_task(
        client, manager["headers"], project, team, title="Late prerequisite",
        start_date=(date.today() - timedelta(days=10)).isoformat(),
        due_date=(date.today() - timedelta(days=2)).isoformat(),
    )
    dependent = make_task(client, manager["headers"], project, team, title="Dependent task")
    client.post(
        "/api/dependencies",
        headers=manager["headers"],
        json={"task_id": dependent["id"], "depends_on_task_id": late["id"]},
    )

    graph = client.get(f"/api/tasks/{dependent['id']}/dependencies", headers=manager["headers"]).json()
    assert graph["prerequisites"][0]["is_prerequisite_delayed"] is True

    risks = client.get(f"/api/dependencies/project/{project['id']}/risks", headers=manager["headers"]).json()
    assert len(risks) == 1
    assert risks[0]["prerequisite_title"] == "Late prerequisite"


def test_cycle_detection_unit():
    from app.services.dependency_service import path_exists, would_create_cycle

    a, b, c = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    edges = [(a, b), (b, c)]
    assert would_create_cycle(edges, c, a) is True
    assert would_create_cycle(edges, c, b) is True
    d = uuid.uuid4()
    assert would_create_cycle(edges, d, a) is False
    assert path_exists({a: {b}}, a, b) is True
    assert path_exists({a: {b}}, b, a) is False
