from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import Field

from app.models.enums import BlockerStatus, Priority
from app.schemas.common import ORMModel
from app.schemas.user import UserBrief


class BlockerCreate(ORMModel):
    project_id: uuid.UUID
    task_id: uuid.UUID | None = None
    title: str = Field(min_length=3, max_length=240)
    description: str | None = None
    severity: Priority = Priority.MEDIUM


class BlockerUpdate(ORMModel):
    title: str | None = Field(None, min_length=3, max_length=240)
    description: str | None = None
    severity: Priority | None = None
    status: BlockerStatus | None = None


class BlockerOut(ORMModel):
    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str
    task_id: uuid.UUID | None
    task_title: str | None
    title: str
    description: str | None
    severity: Priority
    status: BlockerStatus
    reported_by: UserBrief
    resolved_by: UserBrief | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime
    comment_count: int


class BlockerCommentOut(ORMModel):
    id: uuid.UUID
    blocker_id: uuid.UUID
    body: str
    author: UserBrief
    created_at: datetime
