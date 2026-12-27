import { api } from '@/services/api';
import type {
  ActivityEntry,
  Backlog,
  Burndown,
  CapacityEntry,
  CapacityOverview,
  GitHubAvailableRepository,
  GitHubLink,
  GitHubRepository,
  GitHubStatus,
  ProjectGitHubActivity,
  RecommendationResponse,
  SecurityEventEntry,
  SessionInfo,
  Sprint,
  TaskGitHubDetail,
  TimeOffWindow,
  Velocity,
  AppNotification,
  Blocker,
  BlockerComment,
  DashboardData,
  Milestone,
  Page,
  ProjectDetail,
  ProjectSummary,
  Task,
  TaskBoard,
  TaskComment,
  TaskGraph,
  TeamDetail,
  TeamSummary,
  User,
  UserBrief,
  WorkloadResponse,
} from '@/types';

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  refresh_token?: string | null;
  refresh_expires_in?: number | null;
  user: User;
}

export const authApi = {
  login: (email: string, password: string) => api.post<LoginResponse>('/auth/login', { email, password }),
  register: (payload: Record<string, unknown>) => api.post<LoginResponse>('/auth/register', payload),
  me: () => api.get<User>('/auth/me'),
  logout: (payload?: { refresh_token?: string | null; all_sessions?: boolean }) =>
    api.post<{ detail: string }>('/auth/logout', payload ?? {}),
  refresh: (refresh_token: string) => api.post<LoginResponse>('/auth/refresh', { refresh_token }),
  sessions: () => api.get<{ items: SessionInfo[]; total: number }>('/auth/sessions'),
  revokeSession: (id: string) => api.del<{ detail: string }>(`/auth/sessions/${id}`),
  revokeAllSessions: () => api.del<{ detail: string }>('/auth/sessions'),
  changePassword: (current_password: string, new_password: string) =>
    api.post<{ detail: string }>('/auth/change-password', { current_password, new_password }),
};

export const usersApi = {
  list: (params?: Record<string, string | number | boolean | undefined>) => api.get<Page<User>>('/users', params),
  create: (payload: Record<string, unknown>) => api.post<User>('/users', payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<User>(`/users/${id}`, payload),
  updateProfile: (payload: Record<string, unknown>) => api.patch<User>('/users/me', payload),
  deactivate: (id: string) => api.del<{ detail: string }>(`/users/${id}`),
  workload: (id: string) => api.get<Record<string, unknown>>(`/users/${id}/workload`),
};

export const projectsApi = {
  list: (params?: Record<string, string | number | boolean | undefined | string[]>) =>
    api.get<Page<ProjectSummary>>('/projects', params),
  get: (id: string) => api.get<ProjectDetail>(`/projects/${id}`),
  create: (payload: Record<string, unknown>) => api.post<ProjectDetail>('/projects', payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<ProjectDetail>(`/projects/${id}`, payload),
  remove: (id: string) => api.del<{ detail: string }>(`/projects/${id}`),
  health: (id: string) => api.get<ProjectDetail['health']>(`/projects/${id}/health`),
  members: (id: string) => api.get<UserBrief[]>(`/projects/${id}/members`),
  milestones: (id: string) => api.get<Milestone[]>(`/projects/${id}/milestones`),
  createMilestone: (id: string, payload: Record<string, unknown>) =>
    api.post<Milestone>(`/projects/${id}/milestones`, payload),
  updateMilestone: (id: string, milestoneId: string, payload: Record<string, unknown>) =>
    api.patch<Milestone>(`/projects/${id}/milestones/${milestoneId}`, payload),
  deleteMilestone: (id: string, milestoneId: string) =>
    api.del<{ detail: string }>(`/projects/${id}/milestones/${milestoneId}`),
};

export const teamsApi = {
  list: (params?: Record<string, string | boolean | undefined>) => api.get<TeamSummary[]>('/teams', params),
  get: (id: string) => api.get<TeamDetail>(`/teams/${id}`),
  create: (payload: Record<string, unknown>) => api.post<TeamDetail>('/teams', payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<TeamDetail>(`/teams/${id}`, payload),
  syncMembers: (id: string, userIds: string[]) => api.put<TeamDetail>(`/teams/${id}/members`, { user_ids: userIds }),
  remove: (id: string) => api.del<{ detail: string }>(`/teams/${id}`),
};

export const tasksApi = {
  list: (params?: Record<string, string | number | boolean | undefined | string[]>) =>
    api.get<Page<Task>>('/tasks', params),
  get: (id: string) => api.get<Task>(`/tasks/${id}`),
  board: (projectId: string, teamId?: string) =>
    api.get<TaskBoard>('/tasks/board', { project_id: projectId, team_id: teamId }),
  create: (payload: Record<string, unknown>) => api.post<Task>('/tasks', payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<Task>(`/tasks/${id}`, payload),
  updateStatus: (id: string, status: string, progress?: number) =>
    api.patch<Task>(`/tasks/${id}/status`, { status, progress }),
  updateProgress: (id: string, progress: number) => api.patch<Task>(`/tasks/${id}/progress`, { progress }),
  move: (id: string, status: string, position: number) => api.patch<Task>(`/tasks/${id}/move`, { status, position }),
  remove: (id: string) => api.del<{ detail: string }>(`/tasks/${id}`),
  comments: (id: string) => api.get<TaskComment[]>(`/tasks/${id}/comments`),
  addComment: (id: string, body: string) => api.post<TaskComment>(`/tasks/${id}/comments`, { body }),
  dependencies: (id: string) => api.get<TaskGraph>(`/tasks/${id}/dependencies`),
  addDependency: (taskId: string, dependsOnTaskId: string) =>
    api.post<unknown>('/dependencies', { task_id: taskId, depends_on_task_id: dependsOnTaskId }),
  removeDependency: (dependencyId: string, taskId: string) =>
    api.del<{ detail: string }>(`/dependencies/${dependencyId}`, { task_id: taskId }),
  dependencyRisks: (projectId: string) => api.get<Record<string, unknown>[]>(`/dependencies/project/${projectId}/risks`),
};

export const blockersApi = {
  list: (params?: Record<string, string | number | boolean | undefined | string[]>) =>
    api.get<Page<Blocker>>('/blockers', params),
  get: (id: string) => api.get<Blocker>(`/blockers/${id}`),
  create: (payload: Record<string, unknown>) => api.post<Blocker>('/blockers', payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<Blocker>(`/blockers/${id}`, payload),
  remove: (id: string) => api.del<{ detail: string }>(`/blockers/${id}`),
  comments: (id: string) => api.get<BlockerComment[]>(`/blockers/${id}/comments`),
  addComment: (id: string, body: string) => api.post<BlockerComment>(`/blockers/${id}/comments`, { body }),
};

export const notificationsApi = {
  list: (params?: Record<string, string | number | boolean | undefined>) =>
    api.get<Page<AppNotification>>('/notifications', params),
  unreadCount: () => api.get<{ unread: number }>('/notifications/unread-count'),
  markRead: (id: string) => api.post<{ detail: string }>(`/notifications/${id}/read`),
  markAllRead: () => api.post<{ detail: string }>('/notifications/read-all'),
};

export const analyticsApi = {
  dashboard: (params?: Record<string, string | number | undefined>) => api.get<DashboardData>('/analytics/dashboard', params),
  workload: (params?: Record<string, string | undefined>) => api.get<WorkloadResponse>('/analytics/workload', params),
  projectHealth: () => api.get<DashboardData['projects_at_risk']>('/analytics/projects/health'),
};

export const activityApi = {
  feed: (params?: Record<string, string | number | undefined>) => api.get<ActivityEntry[]>('/activity', params),
};

export const sprintsApi = {
  list: (projectId: string, status?: string[]) =>
    api.get<Sprint[]>('/sprints', { project_id: projectId, status }),
  get: (id: string) => api.get<Sprint>(`/sprints/${id}`),
  create: (projectId: string, payload: Record<string, unknown>) =>
    api.post<Sprint>(`/sprints?project_id=${projectId}`, payload),
  update: (id: string, payload: Record<string, unknown>) => api.patch<Sprint>(`/sprints/${id}`, payload),
  remove: (id: string) => api.del<{ detail: string }>(`/sprints/${id}`),
  activate: (id: string) => api.post<Sprint>(`/sprints/${id}/activate`),
  complete: (id: string, moveIncompleteTo?: string) =>
    api.post<{ sprint: Sprint; completed_tasks: number; carried_over_tasks: number; carried_over_points: number }>(
      `/sprints/${id}/complete`,
      moveIncompleteTo ? { move_incomplete_to: moveIncompleteTo } : {},
    ),
  assign: (id: string, taskIds: string[]) =>
    api.post<{ sprint: Sprint; moved: number }>(`/sprints/${id}/tasks`, { task_ids: taskIds }),
  removeTask: (id: string, taskId: string) => api.del<{ sprint: Sprint }>(`/sprints/${id}/tasks/${taskId}`),
  backlog: (projectId: string) => api.get<Backlog>(`/sprints/backlog/${projectId}`),
  burndown: (id: string) => api.get<Burndown>(`/sprints/${id}/burndown`),
  velocity: (projectId: string) => api.get<Velocity>(`/sprints/velocity/${projectId}`),
};

export const workloadApi = {
  capacity: (params?: Record<string, string | undefined>) =>
    api.get<CapacityOverview>('/workload/capacity', params),
  recommendations: (params?: Record<string, string | number | undefined>) =>
    api.get<RecommendationResponse>('/workload/recommendations', params),
  apply: (taskId: string, toUserId: string, note?: string) =>
    api.post<{
      task_id: string;
      title: string;
      assignee_id: string | null;
      assignee_name: string | null;
      previous_assignee_name: string | null;
      message: string;
    }>('/workload/apply', { task_id: taskId, to_user_id: toUserId, note }),
  availability: (userId?: string) => api.get<TimeOffWindow[]>('/workload/availability', { user_id: userId }),
  addAvailability: (payload: Record<string, unknown>) =>
    api.post<TimeOffWindow>('/workload/availability', payload),
  removeAvailability: (id: string) => api.del<{ detail: string }>(`/workload/availability/${id}`),
};

export const githubApi = {
  status: () => api.get<GitHubStatus>('/github/status'),
  connect: (token: string) => api.post<GitHubStatus>('/github/connect', { token }),
  disconnect: () => api.del<{ detail: string }>('/github/disconnect'),
  availableRepositories: () => api.get<GitHubAvailableRepository[]>('/github/repositories'),
  projectRepositories: (projectId: string) =>
    api.get<GitHubRepository[]>(`/projects/${projectId}/repositories`),
  linkRepository: (projectId: string, fullName: string) =>
    api.post<GitHubRepository>(`/projects/${projectId}/repositories`, { full_name: fullName }),
  unlinkRepository: (projectId: string, repositoryId: string) =>
    api.del<{ detail: string }>(`/projects/${projectId}/repositories/${repositoryId}`),
  projectActivity: (projectId: string) =>
    api.get<ProjectGitHubActivity>(`/projects/${projectId}/github/activity`),
  sync: (projectId: string) =>
    api.post<{
      repositories_synced: number;
      commits_seen: number;
      pull_requests_seen: number;
      links_created: number;
      notifications_sent: number;
      rate_limit_remaining: number | null;
      errors: string[];
    }>(`/projects/${projectId}/github/sync`),
  taskLinks: (taskId: string) => api.get<TaskGitHubDetail>(`/github/tasks/${taskId}`),
  createLink: (payload: {
    task_id: string;
    repository_id: string;
    link_type: string;
    identifier: string;
  }) => api.post<GitHubLink>('/github/links', payload),
  deleteLink: (id: string) => api.del<{ detail: string }>(`/github/links/${id}`),
};

export const securityApi = {
  events: (params?: Record<string, string | number | undefined>) =>
    api.get<{ items: SecurityEventEntry[]; total: number; page: number; page_size: number }>(
      '/activity/security',
      params,
    ),
};

export type { CapacityEntry };
