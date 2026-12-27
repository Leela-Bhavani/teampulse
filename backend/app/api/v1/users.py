from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.api.deps import CurrentUser, DbSession, PaginationDep, require_roles
from app.core.exceptions import PermissionDeniedError
from app.models.enums import UserRole
from app.repositories.user_repo import UserRepository
from app.schemas.common import Message, Page
from app.schemas.user import ProfileUpdate, UserCreate, UserPublic, UserUpdate
from app.services import user_service
from app.services.access import Permissions

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("", response_model=Page[UserPublic])
def list_users(
    db: DbSession,
    user: CurrentUser,
    pagination: PaginationDep,
    q: str | None = Query(None, description="Search by name or email"),
    role: UserRole | None = None,
    is_active: bool | None = None,
):
    if user.role not in (UserRole.ADMIN, UserRole.PROJECT_MANAGER, UserRole.TEAM_LEADER):
        # developers may only look themselves up; the UI uses /auth/me
        raise PermissionDeniedError("You are not allowed to list users")
    stmt = UserRepository(db).search(
        user.organization_id, q=q, role=role.value if role else None, is_active=is_active
    )
    rows, total = UserRepository(db).paginate(stmt, pagination.page, pagination.page_size)
    return Page[UserPublic](
        items=[UserPublic.model_validate(u) for u in rows],
        total=total,
        page=pagination.page,
        page_size=pagination.page_size,
    )



@router.post("", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
def create_user(payload: UserCreate, db: DbSession, admin: Annotated[object, Depends(require_roles(UserRole.ADMIN))]):
    created = user_service.create_user(db, actor=admin, payload=payload, organization_id=admin.organization_id)
    db.commit()
    return UserPublic.model_validate(created)


@router.get("/{user_id}", response_model=UserPublic)
def get_user(user_id: uuid.UUID, db: DbSession, user: CurrentUser):
    target = user_service.get_user(db, user_id, user.organization_id)
    if user.id != target.id and user.role not in (UserRole.ADMIN, UserRole.PROJECT_MANAGER, UserRole.TEAM_LEADER):
        raise PermissionDeniedError("You are not allowed to view other users")
    return UserPublic.model_validate(target)


@router.patch("/me", response_model=UserPublic)
def update_profile(payload: ProfileUpdate, db: DbSession, user: CurrentUser):
    updated = user_service.update_user(db, actor=user, user=user, payload=payload)
    db.commit()
    return UserPublic.model_validate(updated)


@router.patch("/{user_id}", response_model=UserPublic)
def update_user(user_id: uuid.UUID, payload: UserUpdate, db: DbSession, user: CurrentUser):
    target = user_service.get_user(db, user_id, user.organization_id)
    updated = user_service.update_user(db, actor=user, user=target, payload=payload)
    db.commit()
    return UserPublic.model_validate(updated)


@router.delete("/{user_id}", response_model=Message)
def deactivate_user(user_id: uuid.UUID, db: DbSession, admin: CurrentUser):
    target = user_service.get_user(db, user_id, admin.organization_id)
    user_service.deactivate_user(db, actor=admin, user=target)
    db.commit()
    return Message(detail=f"{target.full_name} has been deactivated")


@router.get("/{user_id}/workload", response_model=dict)
def user_workload(user_id: uuid.UUID, db: DbSession, user: CurrentUser):
    target = user_service.get_user(db, user_id, user.organization_id)
    if user.id != target.id and user.role == UserRole.DEVELOPER:
        raise PermissionDeniedError("You can only view your own workload")
    return user_service.workload_for_user(db, target)
