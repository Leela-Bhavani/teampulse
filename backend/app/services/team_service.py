"""Team management: creation, membership, leadership, per-team progress and workload."""
from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.enums import NotificationType, UserRole
from app.models.project import Project
from app.models.team import Team
from app.models.user import User
from app.repositories.project_repo import ProjectRepository
from app.repositories.team_repo import TeamRepository
from app.repositories.user_repo import UserRepository
from app.services import serializers, stats_service
from app.services.access import Permissions
from app.services.activity_service import log_activity
from app.services.notification_service import broadcast_project_event, create_notifications
from app.services.user_service import workload_for_user


def _validate_org_users(db: Session, ids: list[uuid.UUID], organization_id: uuid.UUID) -> list[User]:
    if not ids:
        return []
    users = list(UserRepository(db).by_ids(ids))
    if len({u.id for u in users}) != len(set(ids)):
        raise ValidationError("One or more selected users do not exist")
    if any(u.organization_id != organization_id for u in users):
        raise ValidationError("All team members must belong to your organization")
    return users


def create_team(db: Session, *, actor: User, payload) -> Team:
    project = db.get(Project, payload.project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_manage_project(project)

    repo = TeamRepository(db)
    duplicate = db.execute(
        select(Team).where(Team.project_id == project.id, Team.name == payload.name)
    ).scalars().first()
    if duplicate:
        raise ConflictError("A team with this name already exists in this project")

    leader = None
    if payload.leader_id:
        leader = db.get(User, payload.leader_id)
        if not leader or leader.organization_id != actor.organization_id:
            raise ValidationError("Selected team leader does not exist in your organization")

    team = Team(
        project_id=project.id,
        name=payload.name,
        description=payload.description,
        leader_id=payload.leader_id,
    )
    db.add(team)
    db.flush()

    member_ids = list(dict.fromkeys(payload.member_ids))
    members = _validate_org_users(db, member_ids, actor.organization_id)
    for member in members:
        repo.add_member(team.id, member.id)
        ProjectRepository(db).add_member(project.id, member.id)
    if leader and leader.id not in {m.id for m in members}:
        repo.add_member(team.id, leader.id)
        ProjectRepository(db).add_member(project.id, leader.id)

    log_activity(
        db,
        actor=actor,
        action="TEAM_CREATED",
        entity_type="team",
        entity_id=team.id,
        project_id=project.id,
        summary=f"{actor.full_name} created team {team.name} ({len(members)} members)",
    )
    broadcast_project_event(db, project.id, "team:created", {"project_id": str(project.id)})
    return team


def get_team(db: Session, team_id: uuid.UUID, actor: User) -> Team:
    team = TeamRepository(db).get_detail(team_id)
    if not team:
        raise NotFoundError("Team not found")
    project = db.get(Project, team.project_id)
    if not project:
        raise NotFoundError("Project not found")
    Permissions(db, actor).assert_can_view_project(project)
    return team


def list_teams(db: Session, *, actor: User, project_id: uuid.UUID | None = None, mine: bool = False):
    perms = Permissions(db, actor)
    repo = TeamRepository(db)
    if mine:
        teams = list(repo.for_user(actor.id))
    elif project_id:
        project = db.get(Project, project_id)
        if not project:
            raise NotFoundError("Project not found")
        perms.assert_can_view_project(project)
        teams = list(repo.by_project(project_id))
    else:
        visible = perms.visible_project_ids()
        stmt = select(Team).where(Team.project_id.is_not(None))
        if visible is not None:
            stmt = stmt.where(Team.project_id.in_(visible or [uuid.uuid4()]))
        teams = list(db.execute(stmt.order_by(Team.name)).scalars().unique().all())

    aggregates = stats_service.task_aggregates(db, team_ids=[t.id for t in teams])
    member_counts = stats_service.team_member_counts(db, [t.id for t in teams])
    # ensure relations needed by the serializer are loaded
    for team in teams:
        if team.project is None:
            team.project = db.get(Project, team.project_id)
        if team.leader_id and team.leader is None:
            team.leader = db.get(User, team.leader_id)
    return [
        serializers.team_summary(
            db, t, aggregates=aggregates.get(t.id, {}), member_count=member_counts.get(t.id, 0)
        )
        for t in teams
    ]


def team_detail(db: Session, team: Team) -> dict:
    summary = serializers.team_summary(db, team)
    members = [row.user for row in TeamRepository(db).member_rows(team.id)]
    summary["members"] = [serializers.user_brief(m) for m in members]
    summary["workload"] = [workload_for_user(db, m) for m in members]
    return summary


def update_team(db: Session, *, actor: User, team: Team, payload) -> Team:
    Permissions(db, actor).assert_can_manage_team(team)
    data = payload.model_dump(exclude_unset=True)
    if "leader_id" in data and data["leader_id"]:
        leader = db.get(User, data["leader_id"])
        if not leader or leader.organization_id != team.project.organization_id:
            raise ValidationError("Selected team leader does not exist in your organization")
        TeamRepository(db).add_member(team.id, leader.id)
        ProjectRepository(db).add_member(team.project_id, leader.id)
    old_name = team.name
    for field, value in data.items():
        setattr(team, field, value)
    db.flush()
    log_activity(
        db,
        actor=actor,
        action="TEAM_UPDATED",
        entity_type="team",
        entity_id=team.id,
        project_id=team.project_id,
        summary=f"{actor.full_name} updated team {team.name}",
        old_value=old_name,
        new_value=team.name,
    )
    broadcast_project_event(db, team.project_id, "team:updated", {"project_id": str(team.project_id)})
    return team


def sync_members(db: Session, *, actor: User, team: Team, user_ids: list[uuid.UUID]) -> Team:
    Permissions(db, actor).assert_can_manage_team(team)
    repo = TeamRepository(db)
    current = set(repo.member_ids(team.id))
    target = set(user_ids)
    if team.leader_id:
        target.add(team.leader_id)
    _validate_org_users(db, list(target), team.project.organization_id)

    added = target - current
    removed = current - target
    if team.leader_id and team.leader_id in removed:
        removed.discard(team.leader_id)

    for user_id in added:
        repo.add_member(team.id, user_id)
        ProjectRepository(db).add_member(team.project_id, user_id)
    for user_id in removed:
        repo.remove_member(team.id, user_id)

    db.flush()
    if added or removed:
        details = []
        names = {u.id: u.full_name for u in UserRepository(db).by_ids(list(added | removed))}
        if added:
            details.append("added " + ", ".join(names[i] for i in added))
        if removed:
            details.append("removed " + ", ".join(names[i] for i in removed))
        log_activity(
            db,
            actor=actor,
            action="TEAM_MEMBERS_UPDATED",
            entity_type="team",
            entity_id=team.id,
            project_id=team.project_id,
            summary=f"{actor.full_name} {'; '.join(details)} in team {team.name}",
        )
        create_notifications(
            db,
            user_ids=added,
            type_=NotificationType.TASK_ASSIGNED,
            title=f"Added to {team.name}",
            message=f"{actor.full_name} added you to team {team.name} on {team.project.name}.",
            link=f"/teams/{team.id}",
            project_id=team.project_id,
            exclude_user_id=actor.id,
        )
        broadcast_project_event(db, team.project_id, "team:updated", {"project_id": str(team.project_id)})
    return team


def delete_team(db: Session, *, actor: User, team: Team) -> None:
    project = db.get(Project, team.project_id)
    Permissions(db, actor).assert_can_manage_project(project)
    log_activity(
        db,
        actor=actor,
        action="TEAM_DELETED",
        entity_type="team",
        entity_id=team.id,
        project_id=project.id,
        summary=f"{actor.full_name} deleted team {team.name}",
    )
    db.delete(team)
    db.flush()
    broadcast_project_event(db, project.id, "team:deleted", {"project_id": str(project.id)})
