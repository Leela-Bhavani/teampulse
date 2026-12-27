"""Smart workload distribution: capacity, explainable recommendations, approval-only writes."""
from __future__ import annotations

from datetime import date, timedelta

from tests.conftest import make_task


def _flood(client, headers, project, team, assignee_id, *, count=5, hours=20, priority="HIGH", title_prefix="Task"):
    tasks = []
    for index in range(count):
        tasks.append(
            make_task(
                client,
                headers,
                project,
                team,
                title=f"{title_prefix} {index + 1}",
                assignee_id=assignee_id,
                estimated_hours=hours,
                priority=priority,
                due_date=(date.today() + timedelta(days=5)).isoformat(),
            )
        )
    return tasks


def test_capacity_overview_computes_utilisation_from_estimates_and_priority(
    client, manager, project, team, developer
):
    make_task(
        client,
        manager["headers"],
        project,
        team,
        title="Heavy task",
        assignee_id=developer["user"]["id"],
        estimated_hours=20,
        priority="CRITICAL",
    )
    response = client.get(
        "/api/workload/capacity", headers=manager["headers"], params={"project_id": project["id"]}
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["horizon_days"] == 14
    assert data["priority_factors"]["CRITICAL"] > data["priority_factors"]["LOW"]

    entry = next(e for e in data["entries"] if e["user_id"] == developer["user"]["id"])
    assert entry["open_tasks"] == 1
    assert entry["remaining_hours"] == 20.0
    # weighted load applies the priority factor and the due-date urgency factor
    assert entry["weighted_load_hours"] > entry["remaining_hours"]
    assert entry["capacity"]["effective_capacity_hours"] > 0
    assert entry["utilisation"] > 0


def test_time_off_reduces_effective_capacity(client, manager, project, team, developer):
    base = client.get(
        "/api/workload/capacity", headers=manager["headers"], params={"team_id": team["id"]}
    ).json()
    base_entry = next(e for e in base["entries"] if e["user_id"] == developer["user"]["id"])

    created = client.post(
        "/api/workload/availability",
        headers=manager["headers"],
        json={
            "user_id": developer["user"]["id"],
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=6)).isoformat(),
            "hours_per_day": 8,
            "reason": "Annual leave",
        },
    )
    assert created.status_code == 201, created.text

    after = client.get(
        "/api/workload/capacity", headers=manager["headers"], params={"team_id": team["id"]}
    ).json()
    after_entry = next(e for e in after["entries"] if e["user_id"] == developer["user"]["id"])
    assert after_entry["capacity"]["time_off_hours"] > 0
    assert after_entry["capacity"]["effective_capacity_hours"] < base_entry["capacity"]["effective_capacity_hours"]


def test_recommendations_explain_the_move_and_do_not_mutate_data(
    client, manager, project, team, developer, leader
):
    _flood(client, manager["headers"], project, team, developer["user"]["id"])

    response = client.get(
        "/api/workload/recommendations", headers=manager["headers"], params={"project_id": project["id"]}
    )
    assert response.status_code == 200, response.text
    data = response.json()

    overloaded = [e for e in data["entries"] if e["status"] == "OVERLOADED"]
    assert len(overloaded) == 1
    assert overloaded[0]["user_id"] == developer["user"]["id"]

    assert data["recommendations"], "expected at least one recommendation"
    first = data["recommendations"][0]
    assert first["task_id"] is not None
    assert first["to_user_id"] == leader["user"]["id"]
    assert first["to_user_name"] == leader["user"]["full_name"]
    assert first["from_utilisation"] > 100
    assert first["to_utilisation_after"] <= data["thresholds"]["target_percent"]
    assert len(first["reasons"]) >= 3
    assert any("utilisation" in reason for reason in first["reasons"])
    assert any("capacity" in reason for reason in first["reasons"])

    # ---- nothing was reassigned by merely asking for advice ----
    detail = client.get(f"/api/tasks/{first['task_id']}", headers=manager["headers"]).json()
    assert detail["assignee"]["id"] == developer["user"]["id"]


def test_applying_a_recommendation_requires_explicit_approval_and_is_audited(
    client, manager, project, team, developer, leader, admin
):
    tasks = _flood(client, manager["headers"], project, team, developer["user"]["id"], count=3)
    target = tasks[0]

    # a developer cannot move work around
    forbidden = client.post(
        "/api/workload/apply",
        headers=developer["headers"],
        json={"task_id": target["id"], "to_user_id": leader["user"]["id"]},
    )
    assert forbidden.status_code == 403

    applied = client.post(
        "/api/workload/apply",
        headers=manager["headers"],
        json={
            "task_id": target["id"],
            "to_user_id": leader["user"]["id"],
            "note": "Balancing the sprint after Ana's leave",
        },
    )
    assert applied.status_code == 200, applied.text
    body = applied.json()
    assert body["assignee_id"] == leader["user"]["id"]
    assert body["previous_assignee_name"] == developer["user"]["full_name"]

    # persisted
    detail = client.get(f"/api/tasks/{target['id']}", headers=manager["headers"]).json()
    assert detail["assignee"]["id"] == leader["user"]["id"]

    # the receiving person is notified
    notifications = client.get("/api/notifications", headers=leader["headers"]).json()
    assert any("reassigned" in item["title"].lower() for item in notifications["items"])

    # and it lands in both audit trails
    activity = client.get("/api/activity", headers=manager["headers"], params={"limit": 50}).json()
    assert any(entry["action"] == "TASK_REASSIGNED" for entry in activity)
    security = client.get(
        "/api/activity/security", headers=admin["headers"], params={"event_type": "WORKLOAD_REASSIGNED"}
    ).json()
    assert security["total"] >= 1


def test_ineligible_receiver_is_rejected(client, manager, project, team, developer, developer2):
    tasks = _flood(client, manager["headers"], project, team, developer["user"]["id"], count=2)
    response = client.post(
        "/api/workload/apply",
        headers=manager["headers"],
        json={"task_id": tasks[0]["id"], "to_user_id": developer2["user"]["id"]},
    )
    assert response.status_code == 422
    assert "eligible" in response.json()["error"]["message"].lower()


def test_recommendations_escalate_when_nobody_has_capacity(client, manager, project, team, developer, leader):
    _flood(client, manager["headers"], project, team, developer["user"]["id"], title_prefix="Dev task")
    _flood(client, manager["headers"], project, team, leader["user"]["id"], title_prefix="Lead task")

    data = client.get(
        "/api/workload/recommendations", headers=manager["headers"], params={"project_id": project["id"]}
    ).json()
    escalations = [r for r in data["recommendations"] if r["task_id"] is None]
    assert escalations, "expected an escalation recommendation when everyone is at capacity"
    assert any("escalate" in reason.lower() for reason in escalations[0]["reasons"])
    assert data["summary"]["needs_escalation"] >= 1


def test_developers_only_see_their_own_capacity(client, manager, project, team, developer, leader):
    _flood(client, manager["headers"], project, team, developer["user"]["id"], count=2)
    data = client.get("/api/workload/capacity", headers=developer["headers"]).json()
    assert [entry["user_id"] for entry in data["entries"]] == [developer["user"]["id"]]


def test_availability_endpoints_are_scoped(client, manager, team, developer, developer2):
    window = client.post(
        "/api/workload/availability",
        headers=developer["headers"],
        json={
            "user_id": developer["user"]["id"],
            "start_date": date.today().isoformat(),
            "end_date": (date.today() + timedelta(days=2)).isoformat(),
            "hours_per_day": 4,
            "reason": "Conference",
        },
    )
    assert window.status_code == 201
    mine = client.get("/api/workload/availability", headers=developer["headers"]).json()
    assert len(mine) == 1
    # another developer cannot read it
    assert client.get(
        "/api/workload/availability", headers=developer2["headers"], params={"user_id": developer["user"]["id"]}
    ).status_code == 403
    # nor record availability for someone else
    assert client.post(
        "/api/workload/availability",
        headers=developer2["headers"],
        json={
            "user_id": developer["user"]["id"],
            "start_date": date.today().isoformat(),
            "end_date": date.today().isoformat(),
            "hours_per_day": 8,
        },
    ).status_code == 403
