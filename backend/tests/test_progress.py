"""Unit-level tests for the progress engine (used by the API and the dashboards)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.models.enums import Priority, TaskStatus
from app.models.task import Task
from app.services.progress_service import simple_completion_rate, task_completion_fraction, weighted_progress


def _task(status: TaskStatus, progress: int = 0, weight: float = 1.0) -> Task:
    return Task(
        project_id=None,
        title="t",
        created_by_id=None,
        priority=Priority.MEDIUM,
        status=status,
        start_date=date.today(),
        due_date=date.today() + timedelta(days=1),
        progress=progress,
        weight=weight,
    )


def test_empty_task_set_returns_zero():
    assert weighted_progress([]) == 0.0
    assert simple_completion_rate([]) == 0.0


def test_completed_task_contributes_full_weight():
    tasks = [_task(TaskStatus.COMPLETED), _task(TaskStatus.TODO)]
    assert weighted_progress(tasks) == 50.0


def test_in_progress_is_partial_not_complete():
    tasks = [_task(TaskStatus.IN_PROGRESS, progress=40), _task(TaskStatus.TODO)]
    assert weighted_progress(tasks) == 20.0
    assert task_completion_fraction(tasks[0]) == pytest.approx(0.4)


def test_weights_are_respected():
    tasks = [_task(TaskStatus.COMPLETED, weight=3.0), _task(TaskStatus.TODO, weight=1.0)]
    assert weighted_progress(tasks) == 75.0


def test_progress_is_clamped_and_handles_bad_values():
    tasks = [_task(TaskStatus.IN_PROGRESS, progress=100), _task(TaskStatus.IN_PROGRESS, progress=-20)]
    assert weighted_progress(tasks) == 50.0


def test_zero_weight_falls_back_to_default():
    tasks = [_task(TaskStatus.COMPLETED, weight=0), _task(TaskStatus.TODO, weight=0)]
    assert weighted_progress(tasks) == 50.0


def test_api_progress_matches_task_data(client, manager, project, team, developer):
    from tests.conftest import make_task

    a = make_task(client, manager["headers"], project, team, title="Task A", weight=3)
    b = make_task(client, manager["headers"], project, team, title="Task B", weight=1)
    client.patch(f"/api/tasks/{a['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    client.patch(f"/api/tasks/{b['id']}/progress", headers=manager["headers"], json={"progress": 50})

    detail = client.get(f"/api/projects/{project['id']}", headers=manager["headers"]).json()
    # (3*1 + 1*0.5) / 4 = 87.5
    assert detail["progress"] == 87.5
    assert detail["completed_tasks"] == 1


def test_progress_recalculated_after_task_deleted(client, manager, project, team):
    from tests.conftest import make_task

    a = make_task(client, manager["headers"], project, team, title="Task A")
    b = make_task(client, manager["headers"], project, team, title="Task B")
    client.patch(f"/api/tasks/{a['id']}/status", headers=manager["headers"], json={"status": "COMPLETED"})
    assert client.get(f"/api/projects/{project['id']}", headers=manager["headers"]).json()["progress"] == 50.0

    client.delete(f"/api/tasks/{b['id']}", headers=manager["headers"])
    assert client.get(f"/api/projects/{project['id']}", headers=manager["headers"]).json()["progress"] == 100.0
