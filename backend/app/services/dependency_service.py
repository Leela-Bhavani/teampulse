"""Task dependency management with cycle detection.

Graph model: a directed edge `A -> B` means "A depends on B" (B is A's prerequisite).
Adding an edge introduces a cycle exactly when B can already reach A, so we run an iterative
DFS from B over the existing edge set and reject the insert on reachability. This is
equivalent to "topological sort fails" but short-circuits early and cannot recurse deeply.
"""
from __future__ import annotations

import uuid
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, DependencyCycleError, NotFoundError, ValidationError
from app.models.enums import TaskStatus
from app.models.task import Task, TaskDependency
from app.models.user import User
from app.services.activity_service import log_activity


def build_adjacency(edges: list[tuple[uuid.UUID, uuid.UUID]]) -> dict[uuid.UUID, set[uuid.UUID]]:
    graph: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for dependent, prerequisite in edges:
        graph[dependent].add(prerequisite)
    return graph


def path_exists(graph: dict[uuid.UUID, set[uuid.UUID]], start: uuid.UUID, target: uuid.UUID) -> bool:
    """Iterative DFS reachability check."""
    if start == target:
        return True
    stack = [start]
    seen: set[uuid.UUID] = set()
    while stack:
        node = stack.pop()
        if node in seen:
            continue
        seen.add(node)
        for neighbour in graph.get(node, ()):  # type: ignore[arg-type]
            if neighbour == target:
                return True
            if neighbour not in seen:
                stack.append(neighbour)
    return False


def would_create_cycle(
    edges: list[tuple[uuid.UUID, uuid.UUID]], task_id: uuid.UUID, prerequisite_id: uuid.UUID
) -> bool:
    graph = build_adjacency(edges)
    graph[task_id].add(prerequisite_id)
    return path_exists(graph, prerequisite_id, task_id)


def add_dependency(
    db: Session, *, task: Task, prerequisite: Task, actor: User
) -> TaskDependency:
    if task.id == prerequisite.id:
        raise ValidationError("A task cannot depend on itself")
    if task.project_id != prerequisite.project_id:
        raise ValidationError("Dependencies can only be created between tasks of the same project")

    existing = db.execute(
        select(TaskDependency).where(
            TaskDependency.task_id == task.id, TaskDependency.depends_on_task_id == prerequisite.id
        )
    ).scalars().first()
    if existing:
        raise ConflictError("This dependency already exists")

    edges = [(r[0], r[1]) for r in db.execute(
        select(TaskDependency.task_id, TaskDependency.depends_on_task_id)
        .join(Task, Task.id == TaskDependency.task_id)
        .where(Task.project_id == task.project_id)
    ).all()]
    if would_create_cycle(edges, task.id, prerequisite.id):
        raise DependencyCycleError(
            "Circular dependency detected: this prerequisite already (transitively) depends on the task"
        )

    dependency = TaskDependency(
        task_id=task.id, depends_on_task_id=prerequisite.id, created_by_id=actor.id
    )
    db.add(dependency)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="DEPENDENCY_ADDED",
        entity_type="task_dependency",
        entity_id=dependency.id,
        project_id=task.project_id,
        summary=f"{actor.full_name} made \"{task.title}\" depend on \"{prerequisite.title}\"",
        new_value=f"{task.title} -> {prerequisite.title}",
    )
    return dependency


def remove_dependency(db: Session, *, dependency: TaskDependency, actor: User) -> None:
    task = db.get(Task, dependency.task_id)
    prerequisite = db.get(Task, dependency.depends_on_task_id)
    db.delete(dependency)
    db.flush()
    if task and prerequisite:
        log_activity(
            db,
            actor=actor,
            action="DEPENDENCY_REMOVED",
            entity_type="task_dependency",
            entity_id=dependency.id,
            project_id=task.project_id,
            summary=f"{actor.full_name} removed dependency \"{prerequisite.title}\" -> \"{task.title}\"",
            old_value=f"{task.title} -> {prerequisite.title}",
        )


def is_prerequisite_delayed(prerequisite: Task) -> bool:
    from datetime import date

    if prerequisite.status == TaskStatus.COMPLETED:
        return False
    return prerequisite.due_date < date.today()


def task_graph(db: Session, task: Task) -> dict:
    prereq_rows = list(
        db.execute(
            select(TaskDependency).where(TaskDependency.task_id == task.id)
        ).scalars().all()
    )
    dependent_rows = list(
        db.execute(
            select(TaskDependency).where(TaskDependency.depends_on_task_id == task.id)
        ).scalars().all()
    )
    prerequisite_tasks = {
        t.id: t
        for t in db.execute(
            select(Task).where(Task.id.in_([r.depends_on_task_id for r in prereq_rows] or [uuid.uuid4()]))
        ).scalars().all()
    }
    dependent_tasks = {
        t.id: t
        for t in db.execute(
            select(Task).where(Task.id.in_([r.task_id for r in dependent_rows] or [uuid.uuid4()]))
        ).scalars().all()
    }

    prerequisites = []
    blocked_reasons = []
    for row in prereq_rows:
        prereq = prerequisite_tasks.get(row.depends_on_task_id)
        if not prereq:
            continue
        delayed = is_prerequisite_delayed(prereq)
        prerequisites.append(
            {
                "id": row.id,
                "task_id": task.id,
                "task_title": task.title,
                "depends_on_task_id": prereq.id,
                "depends_on_title": prereq.title,
                "depends_on_status": prereq.status,
                "depends_on_due_date": prereq.due_date,
                "is_prerequisite_delayed": delayed,
                "created_at": row.created_at,
            }
        )
        if prereq.status != TaskStatus.COMPLETED:
            blocked_reasons.append(f"Waiting on \"{prereq.title}\" ({prereq.status.value})")

    dependents = []
    for row in dependent_rows:
        dependent = dependent_tasks.get(row.task_id)
        if not dependent:
            continue
        dependents.append(
            {
                "id": row.id,
                "task_id": dependent.id,
                "task_title": dependent.title,
                "depends_on_task_id": task.id,
                "depends_on_title": task.title,
                "depends_on_status": task.status,
                "depends_on_due_date": task.due_date,
                "is_prerequisite_delayed": is_prerequisite_delayed(task),
                "created_at": row.created_at,
            }
        )

    return {
        "prerequisites": prerequisites,
        "dependents": dependents,
        "is_blocked": bool(blocked_reasons),
        "blocked_reason": "; ".join(blocked_reasons) if blocked_reasons else None,
    }


def delayed_dependencies(db: Session, project_id: uuid.UUID) -> list[dict]:
    """Prerequisites that are overdue while their dependent task is still open."""
    rows = db.execute(
        select(TaskDependency, Task)
        .join(Task, Task.id == TaskDependency.task_id)
        .where(Task.project_id == project_id)
    ).all()
    results: list[dict] = []
    for dependency, dependent in rows:
        prereq = db.get(Task, dependency.depends_on_task_id)
        if not prereq:
            continue
        if dependent.status == TaskStatus.COMPLETED:
            continue
        if is_prerequisite_delayed(prereq):
            results.append(
                {
                    "dependency_id": dependency.id,
                    "task_id": dependent.id,
                    "task_title": dependent.title,
                    "prerequisite_id": prereq.id,
                    "prerequisite_title": prereq.title,
                    "prerequisite_due_date": prereq.due_date,
                }
            )
    return results
