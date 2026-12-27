from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import or_, select
from sqlalchemy.orm import joinedload

from app.models.project import Project, ProjectMember
from app.models.team import Team, TeamMember
from app.repositories.base import BaseRepository


class ProjectRepository(BaseRepository[Project]):
    model = Project

    def get_with_manager(self, id_: uuid.UUID) -> Project | None:
        return self.db.execute(
            select(Project).options(joinedload(Project.manager)).where(Project.id == id_)
        ).scalars().first()

    def for_user(self, user_id: uuid.UUID, organization_id: uuid.UUID):
        """Projects the user participates in: managed, team member, or explicit project member."""
        member_project_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user_id)
        team_project_ids = (
            select(Team.project_id)
            .join(TeamMember, TeamMember.team_id == Team.id)
            .where(TeamMember.user_id == user_id)
        )
        leader_project_ids = select(Team.project_id).where(Team.leader_id == user_id)
        stmt = (
            select(Project)
            .options(joinedload(Project.manager))
            .where(
                Project.organization_id == organization_id,
                or_(
                    Project.manager_id == user_id,
                    Project.id.in_(member_project_ids),
                    Project.id.in_(team_project_ids),
                    Project.id.in_(leader_project_ids),
                ),
            )
        )
        return stmt

    def org_projects(self, organization_id: uuid.UUID):
        return (
            select(Project)
            .options(joinedload(Project.manager))
            .where(Project.organization_id == organization_id)
        )

    def add_member(self, project_id: uuid.UUID, user_id: uuid.UUID) -> ProjectMember:
        existing = self.db.execute(
            select(ProjectMember).where(
                ProjectMember.project_id == project_id, ProjectMember.user_id == user_id
            )
        ).scalars().first()
        if existing:
            return existing
        member = ProjectMember(project_id=project_id, user_id=user_id)
        self.db.add(member)
        self.db.flush()
        return member

    def members(self, project_id: uuid.UUID) -> Sequence[ProjectMember]:
        return self.list_all(select(ProjectMember).where(ProjectMember.project_id == project_id))

    def key_exists(self, organization_id: uuid.UUID, key: str) -> bool:
        return (
            self.db.execute(
                select(Project.id).where(Project.organization_id == organization_id, Project.key == key)
            ).first()
            is not None
        )
