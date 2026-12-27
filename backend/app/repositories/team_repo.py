from __future__ import annotations

import uuid
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.models.team import Team, TeamMember
from app.repositories.base import BaseRepository


class TeamRepository(BaseRepository[Team]):
    model = Team

    def get_detail(self, id_: uuid.UUID) -> Team | None:
        return self.db.execute(
            select(Team)
            .options(joinedload(Team.leader), joinedload(Team.project))
            .where(Team.id == id_)
        ).scalars().first()

    def by_project(self, project_id: uuid.UUID) -> Sequence[Team]:
        return self.list_all(
            select(Team)
            .options(joinedload(Team.leader), joinedload(Team.project))
            .where(Team.project_id == project_id)
            .order_by(Team.name)
        )

    def for_user(self, user_id: uuid.UUID) -> Sequence[Team]:
        member_team_ids = select(TeamMember.team_id).where(TeamMember.user_id == user_id)
        return self.list_all(
            select(Team)
            .options(joinedload(Team.leader), joinedload(Team.project))
            .where((Team.leader_id == user_id) | (Team.id.in_(member_team_ids)))
            .order_by(Team.name)
        )

    def led_by(self, user_id: uuid.UUID) -> Sequence[Team]:
        return self.list_all(
            select(Team).options(joinedload(Team.project)).where(Team.leader_id == user_id)
        )

    def member_rows(self, team_id: uuid.UUID) -> Sequence[TeamMember]:
        return self.list_all(
            select(TeamMember).options(joinedload(TeamMember.user)).where(TeamMember.team_id == team_id)
        )

    def member_ids(self, team_id: uuid.UUID) -> list[uuid.UUID]:
        return [r.user_id for r in self.member_rows(team_id)]

    def is_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        return (
            self.db.execute(
                select(TeamMember.id).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
            ).first()
            is not None
        )

    def add_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> TeamMember:
        existing = self.db.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalars().first()
        if existing:
            return existing
        row = TeamMember(team_id=team_id, user_id=user_id)
        self.db.add(row)
        self.db.flush()
        return row

    def remove_member(self, team_id: uuid.UUID, user_id: uuid.UUID) -> bool:
        row = self.db.execute(
            select(TeamMember).where(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        ).scalars().first()
        if not row:
            return False
        self.db.delete(row)
        self.db.flush()
        return True
