from __future__ import annotations

import uuid
from datetime import datetime

from app.schemas.common import ORMModel
from app.schemas.user import UserBrief


class ActivityOut(ORMModel):
    id: uuid.UUID
    action: str
    entity_type: str
    entity_id: uuid.UUID | None
    summary: str
    old_value: str | None
    new_value: str | None
    project_id: uuid.UUID | None
    actor: UserBrief | None
    created_at: datetime
