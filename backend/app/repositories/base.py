"""Thin repository layer: data-access helpers only, no business rules."""
from __future__ import annotations

import uuid
from typing import Any, Generic, Sequence, TypeVar

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.db.base import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    model: type[ModelT]

    def __init__(self, db: Session):
        self.db = db

    # -- reads -------------------------------------------------------------
    def get(self, id_: uuid.UUID) -> ModelT | None:
        return self.db.get(self.model, id_)

    def list_all(self, stmt: Select | None = None) -> Sequence[ModelT]:
        stmt = stmt if stmt is not None else select(self.model)
        return self.db.execute(stmt).scalars().unique().all()

    def paginate(self, stmt: Select, page: int, page_size: int) -> tuple[Sequence[ModelT], int]:
        total = self.db.execute(
            select(func.count()).select_from(stmt.order_by(None).subquery())
        ).scalar_one()
        rows = self.db.execute(stmt.limit(page_size).offset((page - 1) * page_size)).scalars().unique().all()
        return rows, total

    # -- writes ------------------------------------------------------------
    def add(self, obj: ModelT) -> ModelT:
        self.db.add(obj)
        self.db.flush()
        return obj

    def delete(self, obj: ModelT) -> None:
        self.db.delete(obj)
        self.db.flush()

    def update(self, obj: ModelT, **values: Any) -> ModelT:
        for key, value in values.items():
            setattr(obj, key, value)
        self.db.flush()
        self.db.refresh(obj)
        return obj
