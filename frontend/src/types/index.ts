export type Role = 'ADMIN' | 'PROJECT_MANAGER' | 'TEAM_LEADER' | 'DEVELOPER';
export type ProjectStatus = 'PLANNING' | 'ACTIVE' | 'ON_HOLD' | 'COMPLETED' | 'CANCELLED';
export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type TaskStatus = 'TODO' | 'IN_PROGRESS' | 'IN_REVIEW' | 'COMPLETED' | 'BLOCKED';
export type BlockerStatus = 'OPEN' | 'INVESTIGATING' | 'RESOLVED' | 'WONT_FIX';
export type HealthStatus = 'ON_TRACK' | 'AT_RISK' | 'DELAYED';
export type MilestoneStatus = 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'MISSED';
export type NotificationType =
  | 'TASK_ASSIGNED'
  | 'TASK_COMPLETED'
  | 'TASK_OVERDUE'
  | 'BLOCKER_REPORTED'
  | 'BLOCKER_RESOLVED'
  | 'DEADLINE_APPROACHING'
  | 'DEPENDENCY_DELAYED'
  | 'PROJECT_STATUS_CHANGED'
  | 'COMMENT_ADDED';

export interface User {
  id: string;
  organization_id: string;
  email: string;
  full_name: string;
  role: Role;
  job_title: string | null;
  is_active: boolean;
  avatar_color: string;
  created_at: string;
}

export interface UserBrief {
  id: string;
  full_name: string;
  email: string;
  role: Role;
  avatar_color: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface ProjectHealth {
  status: HealthStatus;
  score: number;
  reasons: string[];
  recommendations: string[];
  metrics: {
    total_tasks?: number;
    completed_tasks?: number;
    overdue_tasks?: number;
    blocked_tasks?: number;
    open_blockers?: number;
    critical_blockers?: number;
    progress?: number;
    expected_progress?: number;
    schedule_variance?: number;
    completion_rate?: number;
    days_remaining?: number;
    dependency_delays?: number;
    [key: string]: number | undefined;
  };
}

export interface ProjectSummary {
  id: string;
  key: string;
  name: string;
  description: string | null;
  status: ProjectStatus;
  priority: Priority;
  start_date: string;
  deadline: string;
  manager: UserBrief;
  progress: number;
  task_count: number;
  completed_tasks: number;
  overdue_tasks: number;
  open_blockers: number;
  health_status: HealthStatus;
  team_count: number;
  days_remaining: number;
  created_at: string;
}

export interface ProjectDetail extends ProjectSummary {
  health: ProjectHealth;
  updated_at: string;
}

export interface Milestone {
  id: string;
  project_id: string;
  name: string;
  description: string | null;
  due_date: string;
  status: MilestoneStatus;
  completed_at: string | null;
}

export interface TeamSummary {
  id: string;
  project_id: string;
  project_name: string;
  name: string;
  description: string | null;
  leader: UserBrief | null;
  member_count: number;
  progress: number;
  task_count: number;
  completed_tasks: number;
  open_blockers: number;
  created_at: string;
}

export interface WorkloadEntry {
  user_id: string;
  full_name: string;
  role?: Role;
  avatar_color: string;
  assigned_tasks: number;
  pending_tasks: number;
  in_progress_tasks: number;
  overdue_tasks: number;
  completed_tasks: number;
  estimated_hours: number;
  progress: number;
  is_overloaded: boolean;
  team_names?: string[];
}

export interface TeamDetail extends TeamSummary {
  members: UserBrief[];
  workload: WorkloadEntry[];
}

export interface Task {
  id: string;
  project_id: string;
  project_name: string;
  project_key: string;
  team_id: string | null;
  team_name: string | null;
  title: string;
  description: string | null;
  assignee: UserBrief | null;
  created_by: UserBrief;
  priority: Priority;
  status: TaskStatus;
  start_date: string;
  due_date: string;
  estimated_hours: number | null;
  actual_hours: number | null;
  progress: number;
  weight: number;
  position: number;
  is_overdue: boolean;
  dependency_count: number;
  blocked_by_count: number;
  open_blockers: number;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface TaskComment {
  id: string;
  task_id: string;
  body: string;
  author: UserBrief;
  created_at: string;
}

export interface Dependency {
  id: string;
  task_id: string;
  task_title: string;
  depends_on_task_id: string;
  depends_on_title: string;
  depends_on_status: TaskStatus;
  depends_on_due_date: string;
  is_prerequisite_delayed: boolean;
  created_at: string;
}

export interface TaskGraph {
  prerequisites: Dependency[];
  dependents: Dependency[];
  is_blocked: boolean;
  blocked_reason: string | null;
}

export interface Blocker {
  id: string;
  project_id: string;
  project_name: string;
  task_id: string | null;
  task_title: string | null;
  title: string;
  description: string | null;
  severity: Priority;
  status: BlockerStatus;
  reported_by: UserBrief;
  resolved_by: UserBrief | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  comment_count: number;
}

export interface BlockerComment {
  id: string;
  blocker_id: string;
  body: string;
  author: UserBrief;
  created_at: string;
}

export interface AppNotification {
  id: string;
  type: NotificationType;
  title: string;
  message: string;
  link: string | null;
  project_id: string | null;
  is_read: boolean;
  created_at: string;
}

export interface ActivityEntry {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  summary: string;
  old_value: string | null;
  new_value: string | null;
  project_id: string | null;
  actor: UserBrief | null;
  created_at: string;
}

export interface CountByKey {
  key: string;
  count: number;
}

export interface TrendPoint {
  date: string;
  created: number;
  completed: number;
}

export interface TeamProgressRow {
  team_id: string;
  team_name: string;
  project_name: string;
  progress: number;
  task_count: number;
  completed_tasks: number;
  open_blockers: number;
}

export interface MemberProgressRow {
  user_id: string;
  full_name: string;
  avatar_color: string;
  progress: number;
  assigned_tasks: number;
  completed_tasks: number;
  overdue_tasks: number;
  estimated_hours: number;
  is_overloaded: boolean;
}

export interface UpcomingDeadline {
  task_id: string;
  title: string;
  project_name: string;
  due_date: string;
  days_left: number;
  assignee: string | null;
  priority: Priority;
  status: TaskStatus;
}

export interface ProjectRiskItem {
  id: string;
  key: string;
  name: string;
  status: ProjectStatus;
  progress: number;
  health: ProjectHealth;
}

export interface DashboardData {
  scope: string;
  metrics: Record<string, number>;
  task_status_breakdown: CountByKey[];
  priority_breakdown: CountByKey[];
  project_status_breakdown: CountByKey[];
  completion_trend: TrendPoint[];
  team_progress: TeamProgressRow[];
  member_progress: MemberProgressRow[];
  upcoming_deadlines: UpcomingDeadline[];
  projects_at_risk: ProjectRiskItem[];
  recent_activity: ActivityEntry[];
}

export interface WorkloadResponse {
  threshold_hours: number;
  threshold_tasks: number;
  overloaded_count: number;
  entries: WorkloadEntry[];
}

export interface TaskBoard {
  project_id: string;
  columns: Record<TaskStatus, Task[]>;
}

/* ------------------------------------------------------------------------- */
/* v1.1 — sprints, workload, GitHub, sessions                                 */
/* ------------------------------------------------------------------------- */
export type SprintStatus = 'PLANNED' | 'ACTIVE' | 'COMPLETED';
export type GitHubLinkType = 'COMMIT' | 'PULL_REQUEST';
export type GitHubReviewState = 'approved' | 'changes_requested' | 'pending' | null;

export interface BurndownPoint {
  date: string;
  remaining_points: number;
  ideal_points: number;
  completed_points: number;
}

export interface Burndown {
  sprint_id: string;
  start_date: string;
  end_date: string;
  total_points: number;
  remaining_points: number;
  ideal_remaining: number;
  on_track: boolean;
  projected_days_over: number;
  points: BurndownPoint[];
}

export interface SprintTask {
  id: string;
  title: string;
  status: TaskStatus;
  priority: Priority;
  assignee_id: string | null;
  assignee_name: string | null;
  due_date: string;
  weight: number;
  progress: number;
  sprint_position: number;
}

export interface Sprint {
  id: string;
  project_id: string;
  name: string;
  goal: string | null;
  status: SprintStatus;
  start_date: string;
  end_date: string;
  capacity_hours: number | null;
  committed_points: number | null;
  completed_points: number | null;
  carried_over_points: number | null;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
  task_count: number;
  completed_task_count: number;
  blocked_task_count: number;
  days_total: number;
  days_remaining: number;
  time_elapsed_percent: number;
  total_points: number;
  remaining_points: number;
  progress: number;
  tasks?: SprintTask[];
  burndown?: Burndown | null;
}

export interface Backlog {
  project_id: string;
  total: number;
  total_points: number;
  open_points: number;
  tasks: Omit<SprintTask, 'sprint_position'>[];
}

export interface VelocitySprint {
  sprint_id: string;
  name: string;
  start_date: string;
  end_date: string;
  duration_days: number;
  committed_points: number;
  completed_points: number;
  carried_over_points: number;
  completion_rate: number;
  points_per_day: number;
}

export interface Velocity {
  project_id: string;
  sprints: VelocitySprint[];
  completed_sprints: number;
  average_completed_points: number;
  average_completion_rate: number;
}

export interface CapacityBreakdown {
  weekly_capacity_hours: number;
  working_days_in_horizon: number;
  base_capacity_hours: number;
  time_off_hours: number;
  effective_capacity_hours: number;
  horizon_start: string;
  horizon_end: string;
}

export type WorkloadStatus = 'OVERLOADED' | 'WARNING' | 'BALANCED' | 'UNDERUTILISED';

export interface CapacityEntry {
  user_id: string;
  full_name: string;
  role: Role;
  avatar_color: string;
  open_tasks: number;
  remaining_hours: number;
  weighted_load_hours: number;
  capacity: CapacityBreakdown;
  utilisation: number;
  status: WorkloadStatus;
  critical_tasks: number;
  urgent_tasks: number;
  overdue_tasks: number;
  assumed_estimates: number;
}

export interface CapacityOverview {
  horizon_start: string;
  horizon_end: string;
  horizon_days: number;
  priority_factors: Record<string, number>;
  thresholds: { overload_percent: number; warning_percent: number; target_percent: number };
  totals: {
    people: number;
    overloaded: number;
    warning: number;
    underutilised: number;
    total_load_hours: number;
    total_capacity_hours: number;
  };
  entries: CapacityEntry[];
}

export interface WorkloadRecommendation {
  id: string;
  task_id: string | null;
  task_title: string | null;
  task_status: TaskStatus | null;
  priority: Priority | null;
  due_date: string | null;
  remaining_hours: number | null;
  weighted_hours: number | null;
  from_user_id: string;
  from_user_name: string;
  from_utilisation: number;
  from_utilisation_after: number;
  to_user_id: string | null;
  to_user_name: string | null;
  to_utilisation: number | null;
  to_utilisation_after: number | null;
  score: number;
  reasons: string[];
}

export interface RecommendationResponse extends CapacityOverview {
  generated_at: string;
  recommendations: WorkloadRecommendation[];
  summary: {
    overloaded_people: number;
    recommendations: number;
    actionable: number;
    needs_escalation: number;
  };
}

export interface TimeOffWindow {
  id: string;
  user_id: string;
  start_date: string;
  end_date: string;
  hours_per_day: number;
  reason: string | null;
  status: 'REQUESTED' | 'APPROVED' | 'CANCELLED';
  created_at: string;
}

export interface GitHubStatus {
  connected: boolean;
  api_mode: string;
  github_login: string | null;
  scopes: string | null;
  connected_at: string | null;
  last_used_at: string | null;
  rate_limit_remaining: number | null;
  rate_limit_limit: number | null;
  rate_limit_reset_at: string | null;
  tracked_repositories: number;
}

export interface GitHubAvailableRepository {
  full_name: string;
  owner: string;
  name: string;
  default_branch: string;
  private: boolean;
  description: string | null;
  already_tracked: boolean;
}

export interface GitHubRepository {
  id: string;
  owner: string;
  name: string;
  full_name: string;
  default_branch: string;
  is_private: boolean;
  project_id: string | null;
  project_key: string | null;
  last_synced_at: string | null;
  activity_cached_at: string | null;
  commit_count: number;
  pull_request_count: number;
}

export interface GitHubLink {
  id: string;
  task_id: string;
  link_type: GitHubLinkType;
  external_id: string;
  number: number | null;
  title: string;
  url: string;
  author_login: string | null;
  state: string | null;
  review_state: string | null;
  checks_state: string | null;
  mergeable: boolean | null;
  merged_at: string | null;
  additions: number | null;
  deletions: number | null;
  committed_at: string | null;
  source: string;
  created_at: string;
}

export interface GitHubSuggestion {
  link_type: GitHubLinkType;
  external_id: string;
  repository_id: string | null;
  repository: string | null;
  number: number | null;
  title: string;
  url: string;
  author_login: string | null;
  reason: string;
}

export interface TaskGitHubDetail {
  task_id: string;
  task_reference: string;
  links: GitHubLink[];
  suggestions: GitHubSuggestion[];
  pull_request_summary: Record<string, number>;
  last_synced_at: string | null;
}

export interface ProjectGitHubActivity {
  project_id: string;
  repositories: GitHubRepository[];
  recent_commits: {
    sha: string;
    message: string;
    author_login: string | null;
    committed_at: string;
    url: string;
    repository: string;
  }[];
  recent_pull_requests: {
    number: number;
    title: string;
    state: string;
    author_login: string | null;
    review_state: string | null;
    checks_state: string | null;
    url: string;
    additions: number | null;
    deletions: number | null;
    merged_at: string | null;
    repository: string;
  }[];
  summary: Record<string, number>;
  last_synced_at: string | null;
  stale: boolean;
}

export interface SessionInfo {
  id: string;
  ip_address: string | null;
  user_agent: string | null;
  issued_at: string;
  expires_at: string;
  last_used_at: string | null;
  current: boolean;
}

export interface SecurityEventEntry {
  id: string;
  event_type: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL';
  summary: string;
  actor_id: string | null;
  actor_email: string | null;
  target_user_id: string | null;
  ip_address: string | null;
  user_agent: string | null;
  request_id: string | null;
  metadata: Record<string, unknown> | null;
  created_at: string;
}
