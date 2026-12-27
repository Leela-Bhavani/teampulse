"""Role-based access control primitives shared by services and routes."""
from __future__ import annotations

from enum import Enum


class Role(str, Enum):
    ADMIN = "ADMIN"
    PROJECT_MANAGER = "PROJECT_MANAGER"
    TEAM_LEADER = "TEAM_LEADER"
    DEVELOPER = "DEVELOPER"


ROLE_RANK = {
    Role.ADMIN: 40,
    Role.PROJECT_MANAGER: 30,
    Role.TEAM_LEADER: 20,
    Role.DEVELOPER: 10,
}

#: coarse-grained capability matrix (fine-grained, per-resource checks live in services)
CAPABILITIES: dict[str, set[Role]] = {
    "user:manage": {Role.ADMIN},
    "project:create": {Role.ADMIN, Role.PROJECT_MANAGER},
    "project:read_all": {Role.ADMIN},
    "project:assign_manager": {Role.ADMIN},
    "project:delete": {Role.ADMIN, Role.PROJECT_MANAGER},
    "team:create": {Role.ADMIN, Role.PROJECT_MANAGER},
    "task:create": {Role.ADMIN, Role.PROJECT_MANAGER, Role.TEAM_LEADER},
    "task:assign": {Role.ADMIN, Role.PROJECT_MANAGER, Role.TEAM_LEADER},
    "task:delete": {Role.ADMIN, Role.PROJECT_MANAGER, Role.TEAM_LEADER},
    "blocker:report": {Role.ADMIN, Role.PROJECT_MANAGER, Role.TEAM_LEADER, Role.DEVELOPER},
    "organization:analytics": {Role.ADMIN, Role.PROJECT_MANAGER, Role.TEAM_LEADER, Role.DEVELOPER},
}


def has_capability(role: Role | str, capability: str) -> bool:
    role = Role(role)
    allowed = CAPABILITIES.get(capability, set())
    return role in allowed
