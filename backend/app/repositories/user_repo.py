from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import or_, select

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    model = User

    def by_email(self, email: str, organization_id: uuid.UUID | None = None) -> User | None:
        stmt = select(User).where(User.email == email.lower())
        if organization_id:
            stmt = stmt.where(User.organization_id == organization_id)
        return self.db.execute(stmt).scalars().first()

    def org_users(self, organization_id: uuid.UUID) -> Sequence[User]:
        return self.list_all(
            select(User).where(User.organization_id == organization_id).order_by(User.full_name)
        )

    def search(
        self,
        organization_id: uuid.UUID,
        *,
        q: str | None = None,
        role: str | None = None,
        is_active: bool | None = None,
    ):
        stmt = select(User).where(User.organization_id == organization_id)
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(or_(User.full_name.ilike(like), User.email.ilike(like)))
        if role:
            stmt = stmt.where(User.role == role)
        if is_active is not None:
            stmt = stmt.where(User.is_active == is_active)
        return stmt.order_by(User.full_name)

    def by_ids(self, ids: Sequence[uuid.UUID]) -> Sequence[User]:
        if not ids:
            return []
        return self.list_all(select(User).where(User.id.in_(ids)))
