"""SQLAlchemy models. Importing this package registers every table on Base.metadata."""
from app.models.activity_log import ActivityLog
from app.models.availability import UserTimeOff
from app.models.github import GitHubConnection, GitHubLink, GitHubRepository
from app.models.blocker import Blocker, BlockerComment
from app.models.enums import (
    DEFAULT_TASK_WEIGHT,
    BlockerStatus,
    GitHubLinkSource,
    GitHubLinkType,
    HealthStatus,
    MilestoneStatus,
    NotificationType,
    Priority,
    ProjectStatus,
    SecurityEventType,
    SecuritySeverity,
    SprintStatus,
    TaskStatus,
    TimeOffStatus,
    UserRole,
)
from app.models.milestone import ProjectMilestone
from app.models.notification import Notification
from app.models.organization import Organization
from app.models.project import Project, ProjectMember
from app.models.security import RefreshToken, SecurityEvent
from app.models.sprint import Sprint
from app.models.task import Task, TaskComment, TaskDependency
from app.models.team import Team, TeamMember
from app.models.user import User

__all__ = [
    "ActivityLog",
    "Blocker",
    "BlockerComment",
    "BlockerStatus",
    "DEFAULT_TASK_WEIGHT",
    "GitHubConnection",
    "GitHubLink",
    "GitHubLinkSource",
    "GitHubLinkType",
    "GitHubRepository",
    "HealthStatus",
    "MilestoneStatus",
    "Notification",
    "NotificationType",
    "Organization",
    "Priority",
    "Project",
    "ProjectMember",
    "ProjectMilestone",
    "ProjectStatus",
    "RefreshToken",
    "SecurityEvent",
    "SecurityEventType",
    "SecuritySeverity",
    "Sprint",
    "SprintStatus",
    "Task",
    "TaskComment",
    "TaskDependency",
    "TaskStatus",
    "TimeOffStatus",
    "Team",
    "TeamMember",
    "User",
    "UserRole",
    "UserTimeOff",
]
