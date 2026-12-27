from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, PaginationDep
from app.models.enums import Priority, TaskStatus
from app.repositories.task_repo import TaskRepository
from app.schemas.common import Message, Page
from app.schemas.task import (
    CommentCreate,
    CommentOut,
    TaskCreate,
    TaskGraph,
    TaskMove,
    TaskOut,
    TaskProgressUpdate,
    TaskStatusUpdate,
    TaskUpdate,
)
from app.services import serializers, task_service

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.get("", response_model=Page[TaskOut])
def list_tasks(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    project_id: uuid.UUID | None = None,
    team_id: uuid.UUID | None = None,
    assignee_id: uuid.UUID | None = None,
    status_filter: list[TaskStatus] | None = Query(None, alias="status"),
    priority: list[Priority] | None = Query(None),
    q: str | None = None,
    overdue_only: bool = False,
    mine: bool = False,
    due_before: date | None = None,
    sort_by: str = Query("created_at", pattern="^(created_at|due_date|priority|status|title|progress)$"),
    sort_dir: str = Query("desc", pattern="^(asc|desc)$"),
):
    filters = {
        "project_id": project_id,
        "team_id": team_id,
        "assignee_id": assignee_id,
        "status": [s.value for s in status_filter] if status_filter else None,
        "priority": [p.value for p in priority] if priority else None,
        "q": q,
        "overdue_only": overdue_only,
        "mine": mine,
        "due_before": due_before,
        "sort_by": sort_by,
        "sort_dir": sort_dir,
    }
    items, total = task_service.list_tasks(
        db, actor=user, filters=filters, page=pagination.page, page_size=pagination.page_size
    )
    return Page[TaskOut](items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.get("/board", response_model=dict)
def board(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID = Query(..., description="Project to render"),
    team_id: uuid.UUID | None = None,
):
    return task_service.board(db, actor=user, project_id=project_id, team_id=team_id)


@router.post("", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def create_task(payload: TaskCreate, db: DbSession, user: CurrentUser):
    task = task_service.create_task(db, actor=user, payload=payload)
    db.commit()
    task = task_service.get_task(db, task.id, user)
    return serializers.task_out_many(db, [task])[0]


@router.get("/{task_id}", response_model=TaskOut)
def get_task(task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    return serializers.task_out_many(db, [task])[0]


@router.patch("/{task_id}", response_model=TaskOut)
def update_task(task_id: uuid.UUID, payload: TaskUpdate, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    task_service.update_task(db, actor=user, task=task, payload=payload)
    db.commit()
    return serializers.task_out_many(db, [task_service.get_task(db, task_id, user)])[0]


@router.patch("/{task_id}/status", response_model=TaskOut)
def update_status(task_id: uuid.UUID, payload: TaskStatusUpdate, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    task_service.update_status(db, actor=user, task=task, status=payload.status, progress=payload.progress)
    db.commit()
    return serializers.task_out_many(db, [task_service.get_task(db, task_id, user)])[0]


@router.patch("/{task_id}/progress", response_model=TaskOut)
def update_progress(task_id: uuid.UUID, payload: TaskProgressUpdate, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    task_service.update_progress(db, actor=user, task=task, progress=payload.progress)
    db.commit()
    return serializers.task_out_many(db, [task_service.get_task(db, task_id, user)])[0]


@router.patch("/{task_id}/move", response_model=TaskOut)
def move_task(task_id: uuid.UUID, payload: TaskMove, db: DbSession, user: CurrentUser):
    """Kanban drag & drop endpoint - persists column (status) and ordering in PostgreSQL."""
    task = task_service.get_task(db, task_id, user)
    task_service.move_task(db, actor=user, task=task, status=payload.status, position=payload.position)
    db.commit()
    return serializers.task_out_many(db, [task_service.get_task(db, task_id, user)])[0]


@router.delete("/{task_id}", response_model=Message)
def delete_task(task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    task_service.delete_task(db, actor=user, task=task)
    db.commit()
    return Message(detail="Task deleted")


@router.get("/{task_id}/comments", response_model=list[CommentOut])
def list_comments(task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    return [CommentOut.model_validate(c) for c in task_service.list_comments(db, task)]


@router.post("/{task_id}/comments", response_model=CommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(task_id: uuid.UUID, payload: CommentCreate, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    comment = task_service.add_comment(db, actor=user, task=task, body=payload.body)
    db.commit()
    db.refresh(comment)
    return CommentOut.model_validate(comment)


@router.get("/{task_id}/dependencies", response_model=TaskGraph)
def task_dependencies(task_id: uuid.UUID, db: DbSession, user: CurrentUser):
    task = task_service.get_task(db, task_id, user)
    return task_service.dependencies_for(db, task)
