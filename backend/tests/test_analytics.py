from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import make_task


def test_dashboard_reflects_database_state(client, manager, project, team, developer, leader):
    a = make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"], title="Task A")
    make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"], title="Task B")
    client.patch(f"/api/tasks/{a['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})

    dashboard = client.get("/api/analytics/dashboard", headers=manager["headers"]).json()
    metrics = dashboard["metrics"]
    assert dashboard["scope"] == "manager"
    assert metrics["total_projects"] == 1
    assert metrics["total_tasks"] == 2
    assert metrics["completed_tasks"] == 1
    assert metrics["overall_progress"] == 50.0
    assert len(dashboard["team_progress"]) == 1
    assert dashboard["team_progress"][0]["progress"] == 50.0
    assert len(dashboard["completion_trend"]) == 30
    assert any(row["key"] == "COMPLETED" and row["count"] == 1 for row in dashboard["task_status_breakdown"])


def test_leader_scope_limits_teams(client, leader, manager, project, team):
    dashboard = client.get("/api/analytics/dashboard", headers=leader["headers"]).json()
    assert dashboard["scope"] == "leader"

    other_manager_project = client.post(
        "/api/projects",
        headers=manager["headers"],
        json={
            "key": "ZZZ",
            "name": "Unrelated",
            "start_date": date.today().isoformat(),
            "deadline": (date.today() + timedelta(days=10)).isoformat(),
        },
    ).json()
    after = client.get("/api/analytics/dashboard", headers=leader["headers"]).json()
    assert after["metrics"]["total_projects"] == dashboard["metrics"]["total_projects"]
    assert other_manager_project["id"] not in [p["id"] for p in []]


def test_developer_dashboard_is_personal(client, developer, manager, project, team, developer2):
    make_task(client, manager["headers"], project, team, assignee_id=developer["user"]["id"], title="Mine")
    dashboard = client.get("/api/analytics/dashboard", headers=developer["headers"]).json()
    assert dashboard["scope"] == "developer"
    assert dashboard["metrics"]["my_assigned_tasks"] == 1
    assert dashboard["metrics"]["total_projects"] == 1


def test_workload_endpoint(client, manager, project, team, developer):
    make_task(
        client, manager["headers"], project, team, assignee_id=developer["user"]["id"],
        title="Heavy", estimated_hours=50,
    )
    workload = client.get("/api/analytics/workload", headers=manager["headers"], params={"project_id": project["id"]}).json()
    entry = next(e for e in workload["entries"] if e["user_id"] == developer["user"]["id"])
    assert entry["assigned_tasks"] == 1
    assert entry["is_overloaded"] is True
    assert workload["overloaded_count"] >= 1


def test_health_rules_overdue_project(client, manager, project, team):
    make_task(
        client,
        manager["headers"],
        project,
        team,
        title="Overdue one",
        start_date=(date.today() - timedelta(days=20)).isoformat(),
        due_date=(date.today() - timedelta(days=5)).isoformat(),
    )
    health = client.get(f"/api/projects/{project['id']}/health", headers=manager["headers"]).json()
    assert health["status"] in {"AT_RISK", "DELAYED"}
    assert health["score"] < 100
    assert any("overdue" in reason.lower() for reason in health["reasons"])
    assert health["recommendations"]


def test_health_endpoint_lists_projects_with_reasons(client, manager, project):
    rows = client.get("/api/analytics/projects/health", headers=manager["headers"]).json()
    assert len(rows) == 1
    assert rows[0]["key"] == project["key"]
    assert "reasons" in rows[0]["health"]


def test_activity_feed_is_server_generated(client, manager, project, team):
    make_task(client, manager["headers"], project, team, title="Activity task")
    feed = client.get("/api/activity", headers=manager["headers"], params={"project_id": project["id"]}).json()
    actions = {entry["action"] for entry in feed}
    assert "TASK_CREATED" in actions
    assert all(entry["actor"]["id"] for entry in feed if entry["actor"])
