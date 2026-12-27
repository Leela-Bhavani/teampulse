from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession, PaginationDep
from app.models.enums import BlockerStatus, Priority
from app.schemas.blocker import BlockerCommentOut, BlockerCreate, BlockerOut, BlockerUpdate
from app.schemas.common import Message, Page
from app.schemas.task import CommentCreate
from app.services import blocker_service

router = APIRouter(prefix="/blockers", tags=["Blockers"])


@router.get("", response_model=Page[BlockerOut])
def list_blockers(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    project_id: uuid.UUID | None = None,
    task_id: uuid.UUID | None = None,
    status_filter: list[BlockerStatus] | None = Query(None, alias="status"),
    severity: list[Priority] | None = Query(None),
    open_only: bool = False,
):
    filters = {
        "project_id": project_id,
        "task_id": task_id,
        "status": [s.value for s in status_filter] if status_filter else None,
        "severity": [s.value for s in severity] if severity else None,
        "open_only": open_only,
    }
    items, total = blocker_service.list_blockers(
        db, actor=user, filters=filters, page=pagination.page, page_size=pagination.page_size
    )
    return Page[BlockerOut](items=items, total=total, page=pagination.page, page_size=pagination.page_size)


@router.post("", response_model=BlockerOut, status_code=status.HTTP_201_CREATED)
def create_blocker(payload: BlockerCreate, db: DbSession, user: CurrentUser):
    blocker = blocker_service.create_blocker(db, actor=user, payload=payload)
    db.commit()
    blocker = blocker_service.get_blocker(db, blocker.id, user)
    from app.services.serializers import blocker_out

    project_name = ""
    task_title = None
    from app.models.project import Project
    from app.models.task import Task

    project = db.get(Project, blocker.project_id)
    project_name = project.name if project else ""
    if blocker.task_id:
        task = db.get(Task, blocker.task_id)
        task_title = task.title if task else None
    return blocker_out(blocker, project_name=project_name, task_title=task_title)


@router.get("/{blocker_id}", response_model=BlockerOut)
def get_blocker(blocker_id: uuid.UUID, db: DbSession, user: CurrentUser):
    blocker = blocker_service.get_blocker(db, blocker_id, user)
    from app.models.project import Project
    from app.models.task import Task
    from app.services.serializers import blocker_out

    project = db.get(Project, blocker.project_id)
    task = db.get(Task, blocker.task_id) if blocker.task_id else None
    return blocker_out(
        blocker,
        project_name=project.name if project else "",
        task_title=task.title if task else None,
        comment_count=len(blocker_service.comments(db, blocker)),
    )


@router.patch("/{blocker_id}", response_model=BlockerOut)
def update_blocker(blocker_id: uuid.UUID, payload: BlockerUpdate, db: DbSession, user: CurrentUser):
    blocker = blocker_service.get_blocker(db, blocker_id, user)
    blocker_service.update_blocker(db, actor=user, blocker=blocker, payload=payload)
    db.commit()
    return get_blocker(blocker_id, db, user)


@router.delete("/{blocker_id}", response_model=Message)
def delete_blocker(blocker_id: uuid.UUID, db: DbSession, user: CurrentUser):
    blocker = blocker_service.get_blocker(db, blocker_id, user)
    blocker_service.delete_blocker(db, actor=user, blocker=blocker)
    db.commit()
    return Message(detail="Blocker deleted")


@router.get("/{blocker_id}/comments", response_model=list[BlockerCommentOut])
def list_comments(blocker_id: uuid.UUID, db: DbSession, user: CurrentUser):
    blocker = blocker_service.get_blocker(db, blocker_id, user)
    return [BlockerCommentOut.model_validate(c) for c in blocker_service.comments(db, blocker)]


@router.post("/{blocker_id}/comments", response_model=BlockerCommentOut, status_code=status.HTTP_201_CREATED)
def add_comment(blocker_id: uuid.UUID, payload: CommentCreate, db: DbSession, user: CurrentUser):
    blocker = blocker_service.get_blocker(db, blocker_id, user)
    comment = blocker_service.add_comment(db, actor=user, blocker=blocker, body=payload.body)
    db.commit()
    db.refresh(comment)
    return BlockerCommentOut.model_validate(comment)
