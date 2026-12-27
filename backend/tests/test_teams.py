from __future__ import annotations


def test_create_team_and_members(client, manager, project, leader, developer, developer2):
    response = client.post(
        "/api/teams",
        headers=manager["headers"],
        json={
            "project_id": project["id"],
            "name": "Frontend Squad",
            "leader_id": leader["user"]["id"],
            "member_ids": [developer["user"]["id"], developer2["user"]["id"]],
        },
    )
    assert response.status_code == 201
    body = response.json()
    assert body["leader"]["id"] == leader["user"]["id"]
    assert body["member_count"] == 3
    assert body["progress"] == 0.0


def test_duplicate_team_name_rejected(client, manager, project, team):
    duplicate = client.post(
        "/api/teams",
        headers=manager["headers"],
        json={"project_id": project["id"], "name": team["name"]},
    )
    assert duplicate.status_code == 409


def test_sync_team_members(client, manager, team, developer2):
    response = client.put(
        f"/api/teams/{team['id']}/members",
        headers=manager["headers"],
        json={"user_ids": [developer2["user"]["id"]]},
    )
    assert response.status_code == 200
    member_ids = {m["id"] for m in response.json()["members"]}
    assert developer2["user"]["id"] in member_ids
    assert len(member_ids) == 2  # leader is always kept


def test_developer_cannot_manage_team(client, developer, team):
    response = client.put(
        f"/api/teams/{team['id']}/members",
        headers=developer["headers"],
        json={"user_ids": []},
    )
    assert response.status_code == 403


def test_team_progress_tracks_team_tasks(client, manager, team, developer):
    from tests.conftest import make_task

    first = make_task(client, manager["headers"], {"id": team["project_id"]}, team,
                      assignee_id=developer["user"]["id"], title="Task A")
    make_task(client, manager["headers"], {"id": team["project_id"]}, team,
              assignee_id=developer["user"]["id"], title="Task B")
    client.patch(f"/api/tasks/{first['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})

    detail = client.get(f"/api/teams/{team['id']}", headers=manager["headers"]).json()
    assert detail["task_count"] == 2
    assert detail["completed_tasks"] == 1
    assert detail["progress"] == 50.0
    assert len(detail["workload"]) == 2
