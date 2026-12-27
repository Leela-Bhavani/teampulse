from __future__ import annotations

import uuid

from fastapi import APIRouter

from app.api.deps import CurrentUser, DbSession, PaginationDep
from app.repositories.notification_repo import NotificationRepository
from app.schemas.common import Message, Page
from app.schemas.notification import NotificationOut, UnreadCount

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=Page[NotificationOut])
def list_notifications(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    unread_only: bool = False,
):
    repo = NotificationRepository(db)
    stmt = repo.for_user(user.id, unread_only=unread_only)
    rows, total = repo.paginate(stmt, pagination.page, pagination.page_size)
    return Page[NotificationOut](
        items=[NotificationOut.model_validate(n) for n in rows],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(db: DbSession, user: CurrentUser):
    return UnreadCount(unread=NotificationRepository(db).unread_count(user.id))


@router.post("/{notification_id}/read", response_model=Message)
def mark_read(notification_id: uuid.UUID, db: DbSession, user: CurrentUser):
    repo = NotificationRepository(db)
    if not repo.mark_read(user.id, notification_id):
        from app.core.exceptions import NotFoundError

        raise NotFoundError("Notification not found")
    db.commit()
    return Message(detail="Notification marked as read")


@router.post("/read-all", response_model=Message)
def mark_all_read(db: DbSession, user: CurrentUser):
    count = NotificationRepository(db).mark_all_read(user.id)
    db.commit()
    return Message(detail=f"{count} notification(s) marked as read")
