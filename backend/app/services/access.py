"""Centralised, server-side authorization rules.

Every read/write path in the service layer funnels through this class. Route handlers only
declare the coarse role dependency (`require_roles`); resource-level decisions live here so
they cannot be bypassed by calling the API directly.
"""
from __future__ import annotations

import uuid

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import PermissionDeniedError
from app.models.enums import UserRole
from app.models.project import Project, ProjectMember
from app.models.task import Task
from app.models.team import Team, TeamMember
from app.models.user import User


class Permissions:
    def __init__(self, db: Session, user: User):
        self.db = db
        self.user = user

    # -- helpers -----------------------------------------------------------
    @property
    def is_admin(self) -> bool:
        return self.user.role == UserRole.ADMIN

    @property
    def is_manager(self) -> bool:
        return self.user.role == UserRole.PROJECT_MANAGER

    def managed_project_ids(self) -> list[uuid.UUID]:
        return list(
            self.db.execute(
                select(Project.id).where(Project.manager_id == self.user.id)
            ).scalars().all()
        )

    def led_team_ids(self) -> list[uuid.UUID]:
        return list(
            self.db.execute(select(Team.id).where(Team.leader_id == self.user.id)).scalars().all()
        )

    def member_team_ids(self) -> list[uuid.UUID]:
        return list(
            self.db.execute(
                select(TeamMember.team_id).where(TeamMember.user_id == self.user.id)
            ).scalars().all()
        )

    def _is_project_participant(self, project_id: uuid.UUID) -> bool:
        """Team leader, team member, explicit project member, or assignee within the project."""
        team_ids = set(self.led_team_ids()) | set(self.member_team_ids())
        if team_ids:
            hit = self.db.execute(
                select(Team.id).where(Team.id.in_(team_ids), Team.project_id == project_id)
            ).first()
            if hit:
                return True
        member = self.db.execute(
            select(ProjectMember.id).where(
                ProjectMember.project_id == project_id, ProjectMember.user_id == self.user.id
            )
        ).first()
        if member:
            return True
        assigned = self.db.execute(
            select(Task.id).where(Task.project_id == project_id, Task.assignee_id == self.user.id)
        ).first()
        return assigned is not None

    # -- project-level -----------------------------------------------------
    def can_view_project(self, project: Project) -> bool:
        if project.organization_id != self.user.organization_id:
            return False
        if self.is_admin or self.is_manager:
            # managers get read visibility across the organization (documented in README)
            return True
        if project.manager_id == self.user.id:
            return True
        return self._is_project_participant(project.id)

    def assert_can_view_project(self, project: Project) -> None:
        if not self.can_view_project(project):
            raise PermissionDeniedError("You do not have access to this project")

    def can_manage_project(self, project: Project) -> bool:
        return self.is_admin or project.manager_id == self.user.id

    def assert_can_manage_project(self, project: Project) -> None:
        if not self.can_manage_project(project):
            raise PermissionDeniedError("Only the project manager or an administrator can perform this action")

    def can_manage_members(self, project: Project) -> bool:
        return self.can_manage_project(project)

    # -- team-level --------------------------------------------------------
    def can_manage_team(self, team: Team) -> bool:
        if self.is_admin:
            return True
        if team.leader_id == self.user.id:
            return True
        project = self.db.get(Project, team.project_id)
        return bool(project and project.manager_id == self.user.id)

    def assert_can_manage_team(self, team: Team) -> None:
        if not self.can_manage_team(team):
            raise PermissionDeniedError("Only the team leader, project manager or an administrator can do this")

    def can_view_team(self, team: Team) -> bool:
        project = self.db.get(Project, team.project_id)
        return bool(project and self.can_view_project(project))

    # -- task-level --------------------------------------------------------
    def can_view_task(self, task: Task) -> bool:
        project = self.db.get(Project, task.project_id)
        if not project:
            return False
        if task.assignee_id == self.user.id:
            return True
        return self.can_view_project(project)

    def assert_can_view_task(self, task: Task) -> None:
        if not self.can_view_task(task):
            raise PermissionDeniedError("You do not have access to this task")

    def can_edit_task(self, task: Task) -> bool:
        """Full edit (title, dates, assignment, deletes)."""
        if self.is_admin:
            return True
        project = self.db.get(Project, task.project_id)
        if project and project.manager_id == self.user.id:
            return True
        if task.team_id and task.team_id in set(self.led_team_ids()):
            return True
        # a team leader of *any* team in the same project may plan work for it
        if task.team_id and self._leads_team_in_project(task.project_id):
            return True
        return False

    def _leads_team_in_project(self, project_id: uuid.UUID) -> bool:
        return (
            self.db.execute(
                select(Team.id).where(Team.project_id == project_id, Team.leader_id == self.user.id)
            ).first()
            is not None
        )

    def assert_can_edit_task(self, task: Task) -> None:
        if not self.can_edit_task(task):
            raise PermissionDeniedError("You cannot modify this task")

    def can_update_task_progress(self, task: Task) -> bool:
        """Assignees may update status/progress of their own work; planners may too."""
        return task.assignee_id == self.user.id or self.can_edit_task(task)

    def assert_can_update_task_progress(self, task: Task) -> None:
        if not self.can_update_task_progress(task):
            raise PermissionDeniedError("Only the assignee or a planner can update this task")

    # -- blockers ----------------------------------------------------------
    def can_report_blocker(self, project: Project) -> bool:
        return self.can_view_project(project)

    def can_manage_blocker(self, project: Project) -> bool:
        return self.is_admin or project.manager_id == self.user.id or self._leads_team_in_project(project.id)

    # -- organization ------------------------------------------------------
    def visible_project_ids(self) -> list[uuid.UUID] | None:
        """None means "every project in the organization"."""
        if self.is_admin or self.is_manager:
            return None
        team_ids = set(self.led_team_ids()) | set(self.member_team_ids())
        project_ids: set[uuid.UUID] = set()
        if team_ids:
            project_ids |= set(
                self.db.execute(select(Team.project_id).where(Team.id.in_(team_ids))).scalars().all()
            )
        project_ids |= set(
            self.db.execute(
                select(ProjectMember.project_id).where(ProjectMember.user_id == self.user.id)
            ).scalars().all()
        )
        project_ids |= set(
            self.db.execute(
                select(Project.id).where(
                    or_(Project.manager_id == self.user.id)
                )
            ).scalars().all()
        )
        project_ids |= set(
            self.db.execute(
                select(Task.project_id).where(Task.assignee_id == self.user.id)
            ).scalars().all()
        )
        return list(project_ids)
