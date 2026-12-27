import { useCallback } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  CircleDashed,
  Clock,
  FolderKanban,
  Gauge,
  ListChecks,
  OctagonAlert,
  Users,
} from 'lucide-react';
import { Badge, Card, EmptyState, ErrorState, LoadingState, ProgressBar } from '@/components/ui';
import { HealthPill, PageHeader, PriorityPill, StatCard, StatusPill } from '@/components/common';
import { CompletionTrend, MemberProgressChart, PriorityBars, TaskStatusDonut, TeamProgressChart } from '@/components/charts';
import { analyticsApi } from '@/services';
import { useQuery } from '@/hooks/useQuery';
import { useAuth } from '@/context/AuthContext';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { formatDate, timeAgo } from '@/utils/format';
import { HEALTH_LABEL } from '@/utils/constants';

export default function DashboardPage() {
  const { user } = useAuth();
  const { data, loading, error, refetch } = useQuery((signal) => analyticsApi.dashboard({ days: 30 }), [user?.id]);

  const realtimeRefresh = useCallback(() => void refetch(), [refetch]);
  useRealtimeRefresh(['task:', 'blocker:', 'project:', 'notification'], realtimeRefresh);

  if (loading && !data) return <LoadingState label="Loading your dashboard…" rows={5} />;
  if (error) return <ErrorState message={error.message} onRetry={() => void refetch()} />;
  if (!data) return null;

  const metrics = data.metrics;
  const scope = data.scope;
  const isDeveloper = scope === 'developer';
  const isLeader = scope === 'leader';

  const greeting = new Date().getHours() < 12 ? 'Good morning' : new Date().getHours() < 17 ? 'Good afternoon' : 'Good evening';

  return (
    <div className="space-y-5">
      <PageHeader
        title={`${greeting}, ${user?.full_name.split(' ')[0]}`}
        description={
          isDeveloper
            ? 'Your assigned work, deadlines and blockers across every project you contribute to.'
            : isLeader
              ? 'Team delivery snapshot: workload, progress and blockers that need your attention.'
              : 'Organization-wide delivery health across projects, teams and engineering workload.'
        }
        actions={
          <div className="flex items-center gap-2">
            <Badge tone="brand">{scope === 'admin' ? 'Organization view' : scope === 'manager' ? 'Portfolio view' : isLeader ? 'Team view' : 'Personal view'}</Badge>
            <Link
              to="/analytics"
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 shadow-sm transition hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              Deep dive <ArrowUpRight className="h-3.5 w-3.5" />
            </Link>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {isDeveloper ? (
          <>
            <StatCard label="My tasks" value={metrics.my_assigned_tasks ?? 0} hint={`${metrics.in_progress_tasks} in progress`} icon={<ListChecks className="h-4 w-4" />} />
            <StatCard label="Completed" value={metrics.completed_tasks ?? 0} hint={`${metrics.completion_rate}% completion rate`} icon={<CheckCircle2 className="h-4 w-4" />} tone="success" />
            <StatCard label="Overdue" value={metrics.my_overdue_tasks ?? 0} hint="Needs attention today" icon={<AlertTriangle className="h-4 w-4" />} tone="danger" />
            <StatCard label="Remaining effort" value={`${metrics.remaining_effort_hours ?? 0}h`} hint="Across open tasks" icon={<Clock className="h-4 w-4" />} tone="warning" />
          </>
        ) : (
          <>
            <StatCard label="Active projects" value={metrics.active_projects ?? 0} hint={`${metrics.total_projects} total projects`} icon={<FolderKanban className="h-4 w-4" />} />
            <StatCard
              label={isLeader ? 'Team tasks' : 'Overall progress'}
              value={isLeader ? metrics.total_tasks ?? 0 : `${metrics.overall_progress ?? 0}%`}
              hint={isLeader ? `${metrics.completed_tasks} completed` : `${metrics.completed_tasks}/${metrics.total_tasks} tasks done`}
              icon={<Gauge className="h-4 w-4" />}
              tone="success"
            />
            <StatCard label="Overdue tasks" value={metrics.overdue_tasks ?? 0} hint={`${metrics.upcoming_deadlines} due in 7 days`} icon={<CalendarClock className="h-4 w-4" />} tone="warning" />
            <StatCard label="Open blockers" value={metrics.open_blockers ?? 0} hint={`${metrics.critical_blockers} critical`} icon={<OctagonAlert className="h-4 w-4" />} tone="danger" />
          </>
        )}
      </div>

      {!isDeveloper ? (
        <div className="grid gap-4 xl:grid-cols-3">
          <Card className="p-4 xl:col-span-2">
            <div className="mb-2 flex items-center justify-between">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Completion trend</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">Tasks created vs completed · last 30 days</p>
              </div>
            </div>
            <CompletionTrend data={data.completion_trend} />
          </Card>

          <Card className="p-4">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Task status</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">Distribution across the pipeline</p>
            <TaskStatusDonut data={data.task_status_breakdown} />
          </Card>
        </div>
      ) : null}

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Projects needing attention</h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">Rule-based health engine · reasons and recommendations</p>
            </div>
            <Link to="/health" className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-300">
              All projects
            </Link>
          </div>
          {data.projects_at_risk.length === 0 ? (
            <EmptyState icon={<CheckCircle2 className="h-5 w-5" />} title="Every project is on track" description="No overdue tasks, blockers or schedule variance detected." />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.projects_at_risk.slice(0, 4).map((project) => (
                <li key={project.id} className="px-5 py-3.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Badge tone="neutral">{project.key}</Badge>
                      <Link to={`/projects/${project.id}`} className="text-sm font-semibold text-slate-800 hover:text-brand-600 dark:text-slate-100 dark:hover:text-brand-300">
                        {project.name}
                      </Link>
                      <HealthPill status={project.health.status} score={project.health.score} />
                    </div>
                    <span className="text-xs text-slate-500 dark:text-slate-400">{project.progress}% complete</span>
                  </div>
                  <ul className="mt-1.5 space-y-0.5">
                    {project.health.reasons.slice(0, 2).map((reason) => (
                      <li key={reason} className="text-xs text-slate-500 dark:text-slate-400">
                        • {reason}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Upcoming deadlines</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">Next 14 days</p>
          </div>
          {data.upcoming_deadlines.length === 0 ? (
            <EmptyState icon={<CalendarClock className="h-5 w-5" />} title="No upcoming deadlines" />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.upcoming_deadlines.slice(0, 6).map((item) => (
                <li key={item.task_id} className="flex items-start justify-between gap-2 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{item.title}</p>
                    <p className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400">
                      {item.project_name} · {item.assignee ?? 'Unassigned'}
                    </p>
                  </div>
                  <div className="shrink-0 text-right">
                    <p className={`text-[11px] font-semibold ${item.days_left <= 2 ? 'text-rose-600 dark:text-rose-400' : 'text-slate-600 dark:text-slate-300'}`}>
                      {item.days_left === 0 ? 'Today' : `${item.days_left}d`}
                    </p>
                    <p className="text-[10px] text-slate-400">{formatDate(item.due_date)}</p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-3">
        <Card className="p-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Team progress</h2>
          <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Weighted completion per team</p>
          <TeamProgressChart data={data.team_progress} />
        </Card>
        <Card className="p-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">{isDeveloper ? 'My progress' : 'Member progress'}</h2>
          <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Weighted completion per person</p>
          <MemberProgressChart data={data.member_progress} />
        </Card>
        <Card className="p-4">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Priority mix</h2>
          <p className="mb-2 text-xs text-slate-500 dark:text-slate-400">Tasks by priority</p>
          <PriorityBars data={data.priority_breakdown} />
        </Card>
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <Card>
          <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Recent activity</h2>
            <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
              <CircleDashed className="h-3 w-3" /> server-side audit log
            </span>
          </div>
          {data.recent_activity.length === 0 ? (
            <EmptyState icon={<Clock className="h-5 w-5" />} title="No activity yet" description="Actions performed in your projects will appear here." />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {data.recent_activity.map((entry) => (
                <li key={entry.id} className="flex items-start gap-2.5 px-5 py-2.5">
                  <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />
                  <div className="min-w-0 flex-1">
                    <p className="text-xs text-slate-700 dark:text-slate-300">{entry.summary}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">
                      {entry.actor?.full_name ?? 'System'} · {timeAgo(entry.created_at)}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <Card>
          <div className="border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Delivery snapshot</h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">Live numbers from PostgreSQL</p>
          </div>
          <div className="grid grid-cols-2 gap-3 p-5 text-sm">
            <SnapshotRow label="Projects at risk" value={metrics.projects_at_risk ?? 0} tone="warning" />
            <SnapshotRow label="Delayed projects" value={metrics.projects_delayed ?? 0} tone="danger" />
            <SnapshotRow label="Blocked tasks" value={metrics.blocked_tasks ?? 0} tone="danger" />
            <SnapshotRow label="In review" value={metrics.in_review_tasks ?? 0} />
            <SnapshotRow label="Planning" value={metrics.pending_tasks ?? 0} />
            <SnapshotRow label="Contributors" value={metrics.team_members ?? 0} tone="success" />
          </div>
          <div className="border-t border-slate-100 px-5 py-3 dark:border-slate-800">
            <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
              <span className="inline-flex items-center gap-1">
                <Users className="h-3.5 w-3.5" /> Overall weighted progress
              </span>
              <span className="font-semibold text-slate-700 dark:text-slate-200">{metrics.overall_progress ?? 0}%</span>
            </div>
            <ProgressBar value={metrics.overall_progress ?? 0} className="mt-1.5" />
          </div>
        </Card>
      </div>

      <p className="text-[11px] text-slate-400 dark:text-slate-500">
        Health classification: {Object.values(HEALTH_LABEL).join(' · ')} — computed by the backend rule engine on every request.
      </p>
    </div>
  );
}

function SnapshotRow({ label, value, tone }: { label: string; value: number; tone?: 'success' | 'warning' | 'danger' }) {
  const tones = {
    success: 'text-emerald-600 dark:text-emerald-400',
    warning: 'text-amber-600 dark:text-amber-400',
    danger: 'text-rose-600 dark:text-rose-400',
  };
  return (
    <div className="rounded-lg border border-slate-100 px-3 py-2 dark:border-slate-800">
      <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</p>
      <p className={`mt-0.5 text-lg font-semibold ${tone ? tones[tone] : 'text-slate-800 dark:text-slate-100'}`}>{value}</p>
    </div>
  );
}
