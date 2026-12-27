from __future__ import annotations

import uuid

from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.core.exceptions import NotFoundError
from app.schemas.common import Message
from app.schemas.team import TeamCreate, TeamDetail, TeamMembersUpdate, TeamSummary, TeamUpdate
from app.services import team_service

router = APIRouter(prefix="/teams", tags=["Teams"])


@router.get("", response_model=list[TeamSummary])
def list_teams(
    db: DbSession,
    user: CurrentUser,
    project_id: uuid.UUID | None = None,
    mine: bool = False,
):
    return team_service.list_teams(db, actor=user, project_id=project_id, mine=mine)


@router.post("", response_model=TeamDetail, status_code=status.HTTP_201_CREATED)
def create_team(payload: TeamCreate, db: DbSession, user: CurrentUser):
    team = team_service.create_team(db, actor=user, payload=payload)
    db.commit()
    team = team_service.get_team(db, team.id, user)
    return team_service.team_detail(db, team)


@router.get("/{team_id}", response_model=TeamDetail)
def get_team(team_id: uuid.UUID, db: DbSession, user: CurrentUser):
    team = team_service.get_team(db, team_id, user)
    return team_service.team_detail(db, team)


@router.patch("/{team_id}", response_model=TeamDetail)
def update_team(team_id: uuid.UUID, payload: TeamUpdate, db: DbSession, user: CurrentUser):
    team = team_service.get_team(db, team_id, user)
    team_service.update_team(db, actor=user, team=team, payload=payload)
    db.commit()
    return team_service.team_detail(db, team_service.get_team(db, team_id, user))


@router.put("/{team_id}/members", response_model=TeamDetail)
def sync_members(team_id: uuid.UUID, payload: TeamMembersUpdate, db: DbSession, user: CurrentUser):
    team = team_service.get_team(db, team_id, user)
    team_service.sync_members(db, actor=user, team=team, user_ids=payload.user_ids)
    db.commit()
    return team_service.team_detail(db, team_service.get_team(db, team_id, user))


@router.delete("/{team_id}", response_model=Message)
def delete_team(team_id: uuid.UUID, db: DbSession, user: CurrentUser):
    team = team_service.get_team(db, team_id, user)
    team_service.delete_team(db, actor=user, team=team)
    db.commit()
    return Message(detail="Team deleted")
