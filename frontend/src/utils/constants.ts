import type { BlockerStatus, HealthStatus, NotificationType, Priority, ProjectStatus, Role, TaskStatus } from '@/types';

export const TASK_STATUSES: { value: TaskStatus; label: string; accent: string; dot: string }[] = [
  { value: 'TODO', label: 'To Do', accent: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300', dot: 'bg-slate-400' },
  { value: 'IN_PROGRESS', label: 'In Progress', accent: 'bg-blue-50 text-blue-700 dark:bg-blue-950 dark:text-blue-300', dot: 'bg-blue-500' },
  { value: 'IN_REVIEW', label: 'In Review', accent: 'bg-amber-50 text-amber-700 dark:bg-amber-950 dark:text-amber-300', dot: 'bg-amber-500' },
  { value: 'COMPLETED', label: 'Completed', accent: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300', dot: 'bg-emerald-500' },
  { value: 'BLOCKED', label: 'Blocked', accent: 'bg-rose-50 text-rose-700 dark:bg-rose-950 dark:text-rose-300', dot: 'bg-rose-500' },
];

export const TASK_STATUS_LABEL: Record<TaskStatus, string> = TASK_STATUSES.reduce(
  (acc, item) => ({ ...acc, [item.value]: item.label }),
  {} as Record<TaskStatus, string>,
);

export const PRIORITIES: Priority[] = ['LOW', 'MEDIUM', 'HIGH', 'CRITICAL'];

export const PRIORITY_STYLES: Record<Priority, string> = {
  LOW: 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
  MEDIUM: 'bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300',
  HIGH: 'bg-orange-50 text-orange-700 dark:bg-orange-950 dark:text-orange-300',
  CRITICAL: 'bg-rose-50 text-rose-700 dark:bg-rose-950 dark:text-rose-300',
};

export const PROJECT_STATUSES: ProjectStatus[] = ['PLANNING', 'ACTIVE', 'ON_HOLD', 'COMPLETED', 'CANCELLED'];

export const PROJECT_STATUS_LABEL: Record<ProjectStatus, string> = {
  PLANNING: 'Planning',
  ACTIVE: 'Active',
  ON_HOLD: 'On Hold',
  COMPLETED: 'Completed',
  CANCELLED: 'Cancelled',
};

export const PROJECT_STATUS_STYLES: Record<ProjectStatus, string> = {
  PLANNING: 'bg-violet-50 text-violet-700 ring-violet-200 dark:bg-violet-950 dark:text-violet-300 dark:ring-violet-900',
  ACTIVE: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950 dark:text-emerald-300 dark:ring-emerald-900',
  ON_HOLD: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950 dark:text-amber-300 dark:ring-amber-900',
  COMPLETED: 'bg-slate-100 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700',
  CANCELLED: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950 dark:text-rose-300 dark:ring-rose-900',
};

export const HEALTH_LABEL: Record<HealthStatus, string> = {
  ON_TRACK: 'On Track',
  AT_RISK: 'At Risk',
  DELAYED: 'Delayed',
};

export const HEALTH_STYLES: Record<HealthStatus, string> = {
  ON_TRACK: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950 dark:text-emerald-300 dark:ring-emerald-900',
  AT_RISK: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950 dark:text-amber-300 dark:ring-amber-900',
  DELAYED: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950 dark:text-rose-300 dark:ring-rose-900',
};

export const BLOCKER_STATUS_LABEL: Record<BlockerStatus, string> = {
  OPEN: 'Open',
  INVESTIGATING: 'Investigating',
  RESOLVED: 'Resolved',
  WONT_FIX: 'Won\'t Fix',
};

export const BLOCKER_STATUS_STYLES: Record<BlockerStatus, string> = {
  OPEN: 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950 dark:text-rose-300 dark:ring-rose-900',
  INVESTIGATING: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950 dark:text-amber-300 dark:ring-amber-900',
  RESOLVED: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950 dark:text-emerald-300 dark:ring-emerald-900',
  WONT_FIX: 'bg-slate-100 text-slate-600 ring-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:ring-slate-700',
};

export const ROLE_LABEL: Record<Role, string> = {
  ADMIN: 'Administrator',
  PROJECT_MANAGER: 'Project Manager',
  TEAM_LEADER: 'Team Leader',
  DEVELOPER: 'Developer',
};

export const NOTIFICATION_META: Record<NotificationType, { label: string; tone: string }> = {
  TASK_ASSIGNED: { label: 'Task assigned', tone: 'text-blue-600 dark:text-blue-400' },
  TASK_COMPLETED: { label: 'Task completed', tone: 'text-emerald-600 dark:text-emerald-400' },
  TASK_OVERDUE: { label: 'Task overdue', tone: 'text-rose-600 dark:text-rose-400' },
  BLOCKER_REPORTED: { label: 'Blocker reported', tone: 'text-orange-600 dark:text-orange-400' },
  BLOCKER_RESOLVED: { label: 'Blocker resolved', tone: 'text-emerald-600 dark:text-emerald-400' },
  DEADLINE_APPROACHING: { label: 'Deadline approaching', tone: 'text-amber-600 dark:text-amber-400' },
  DEPENDENCY_DELAYED: { label: 'Dependency', tone: 'text-violet-600 dark:text-violet-400' },
  PROJECT_STATUS_CHANGED: { label: 'Project update', tone: 'text-indigo-600 dark:text-indigo-400' },
  COMMENT_ADDED: { label: 'New comment', tone: 'text-slate-600 dark:text-slate-300' },
};

export const CHART_COLORS = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6', '#14b8a6'];
