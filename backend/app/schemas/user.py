from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import EmailStr, Field

from app.models.enums import UserRole
from app.schemas.common import ORMModel


class UserBase(ORMModel):
    email: EmailStr
    full_name: str
    role: UserRole
    job_title: str | None = None


class UserPublic(UserBase):
    id: uuid.UUID
    organization_id: uuid.UUID
    is_active: bool
    avatar_color: str
    created_at: datetime


class UserBrief(ORMModel):
    id: uuid.UUID
    full_name: str
    email: EmailStr
    role: UserRole
    avatar_color: str


class UserCreate(ORMModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.DEVELOPER
    job_title: str | None = Field(None, max_length=120)


class UserUpdate(ORMModel):
    full_name: str | None = Field(None, min_length=2, max_length=160)
    job_title: str | None = Field(None, max_length=120)
    role: UserRole | None = None
    is_active: bool | None = None


class ProfileUpdate(ORMModel):
    full_name: str | None = Field(None, min_length=2, max_length=160)
    job_title: str | None = Field(None, max_length=120)


class UserWorkload(ORMModel):
    user_id: uuid.UUID
    full_name: str
    avatar_color: str
    assigned_tasks: int
    pending_tasks: int
    in_progress_tasks: int
    overdue_tasks: int
    completed_tasks: int
    estimated_hours: float
    progress: float
    is_overloaded: bool
