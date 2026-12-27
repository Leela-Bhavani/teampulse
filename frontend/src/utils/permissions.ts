import type { ProjectSummary, Role, Task, TeamDetail, User } from '@/types';

/**
 * UI-side mirrors of the backend rules. The API is always the source of truth;
 * these helpers only decide which controls are worth rendering.
 */
export function canCreateProject(user?: User | null): boolean {
  return Boolean(user && (user.role === 'ADMIN' || user.role === 'PROJECT_MANAGER'));
}

export function canManageProject(user: User | null | undefined, project?: { manager?: { id: string } | null } | null) {
  if (!user) return false;
  if (user.role === 'ADMIN') return true;
  return user.role === 'PROJECT_MANAGER' && project?.manager?.id === user.id;
}

export function canPlanTasks(user?: User | null): boolean {
  return Boolean(user && ['ADMIN', 'PROJECT_MANAGER', 'TEAM_LEADER'].includes(user.role));
}

export function canEditTask(user: User | null | undefined, task?: Task | null): boolean {
  if (!user || !task) return false;
  if (canPlanTasks(user)) return true;
  return task.assignee?.id === user.id;
}

export function canUpdateTaskStatus(user: User | null | undefined, task?: Task | null): boolean {
  if (!user || !task) return false;
  if (canPlanTasks(user)) return true;
  return task.assignee?.id === user.id;
}

export function canManageTeam(user?: User | null, team?: TeamDetail | null): boolean {
  if (!user) return false;
  if (user.role === 'ADMIN') return true;
  if (user.role === 'PROJECT_MANAGER') return true; // refined server-side per project
  return Boolean(team && team.leader?.id === user.id);
}

export function canManageUsers(user?: User | null): boolean {
  return user?.role === 'ADMIN';
}

export function canViewAllProjects(role?: Role): boolean {
  return role === 'ADMIN' || role === 'PROJECT_MANAGER';
}

export function isPlanner(project: ProjectSummary | null | undefined, user?: User | null): boolean {
  return canManageProject(user, project) || canPlanTasks(user);
}
