from __future__ import annotations

import uuid
from datetime import date
from typing import Sequence

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import joinedload

from app.models.enums import TaskStatus
from app.models.project import Project
from app.models.task import Task, TaskDependency
from app.models.team import Team
from app.repositories.base import BaseRepository


class TaskRepository(BaseRepository[Task]):
    model = Task

    def base_query(self):
        return select(Task).options(
            joinedload(Task.assignee), joinedload(Task.created_by)
        )

    def get_detail(self, id_: uuid.UUID) -> Task | None:
        return self.db.execute(self.base_query().where(Task.id == id_)).scalars().first()

    def search(
        self,
        *,
        project_ids: Sequence[uuid.UUID] | None = None,
        project_id: uuid.UUID | None = None,
        team_id: uuid.UUID | None = None,
        assignee_id: uuid.UUID | None = None,
        status: list[TaskStatus] | None = None,
        priority: list[str] | None = None,
        q: str | None = None,
        overdue_only: bool = False,
        due_before: date | None = None,
        sort_by: str = "created_at",
        sort_dir: str = "desc",
    ):
        stmt = self.base_query()
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        if project_id:
            stmt = stmt.where(Task.project_id == project_id)
        if team_id:
            stmt = stmt.where(Task.team_id == team_id)
        if assignee_id:
            stmt = stmt.where(Task.assignee_id == assignee_id)
        if status:
            stmt = stmt.where(Task.status.in_(status))
        if priority:
            stmt = stmt.where(Task.priority.in_(priority))
        if q:
            like = f"%{q.lower()}%"
            stmt = stmt.where(or_(Task.title.ilike(like), Task.description.ilike(like)))
        if overdue_only:
            stmt = stmt.where(Task.due_date < date.today(), Task.status != TaskStatus.COMPLETED)
        if due_before:
            stmt = stmt.where(Task.due_date <= due_before)

        sort_columns = {
            "created_at": Task.created_at,
            "due_date": Task.due_date,
            "priority": Task.priority,
            "status": Task.status,
            "title": Task.title,
            "progress": Task.progress,
        }
        column = sort_columns.get(sort_by, Task.created_at)
        stmt = stmt.order_by(column.desc() if sort_dir == "desc" else column.asc(), Task.position)
        return stmt

    def board(self, project_id: uuid.UUID, team_id: uuid.UUID | None = None) -> Sequence[Task]:
        stmt = self.base_query().where(Task.project_id == project_id)
        if team_id:
            stmt = stmt.where(Task.team_id == team_id)
        return self.list_all(stmt.order_by(Task.position, Task.created_at))

    def for_project(self, project_id: uuid.UUID) -> Sequence[Task]:
        return self.list_all(select(Task).where(Task.project_id == project_id))

    def for_team(self, team_id: uuid.UUID) -> Sequence[Task]:
        return self.list_all(select(Task).where(Task.team_id == team_id))

    def for_assignee(self, user_id: uuid.UUID) -> Sequence[Task]:
        return self.list_all(self.base_query().where(Task.assignee_id == user_id))

    def accessible_project_ids(self, user_id: uuid.UUID) -> Sequence[uuid.UUID]:
        from app.models.team import TeamMember

        member_team_ids = select(TeamMember.team_id).where(TeamMember.user_id == user_id)
        stmt = select(Task.project_id).where(
            or_(
                Task.assignee_id == user_id,
                Task.team_id.in_(member_team_ids),
            )
        )
        return [r for r in self.db.execute(stmt).scalars().all()]

    # -- dependencies ------------------------------------------------------
    def prerequisites(self, task_id: uuid.UUID) -> Sequence[TaskDependency]:
        return self.list_all(select(TaskDependency).where(TaskDependency.task_id == task_id))

    def dependents(self, task_id: uuid.UUID) -> Sequence[TaskDependency]:
        return self.list_all(select(TaskDependency).where(TaskDependency.depends_on_task_id == task_id))

    def dependency_edges(self, project_id: uuid.UUID) -> list[tuple[uuid.UUID, uuid.UUID]]:
        """All (task -> prerequisite) edges for tasks in a project (used by the cycle detector)."""
        stmt = (
            select(TaskDependency.task_id, TaskDependency.depends_on_task_id)
            .join(Task, Task.id == TaskDependency.task_id)
            .where(Task.project_id == project_id)
        )
        return [(r[0], r[1]) for r in self.db.execute(stmt).all()]

    def overdue(self, project_ids: Sequence[uuid.UUID] | None = None) -> Sequence[Task]:
        stmt = select(Task).where(Task.due_date < date.today(), Task.status != TaskStatus.COMPLETED)
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        return self.list_all(stmt)

    def due_between(self, start: date, end: date, project_ids: Sequence[uuid.UUID] | None = None):
        stmt = select(Task).where(
            and_(Task.due_date >= start, Task.due_date <= end, Task.status != TaskStatus.COMPLETED)
        )
        if project_ids is not None:
            stmt = stmt.where(Task.project_id.in_(project_ids))
        return self.list_all(stmt.order_by(Task.due_date))
