import { useCallback, useMemo, useState } from 'react';
import { CalendarClock, CheckCircle2, Clock, ListChecks } from 'lucide-react';
import { Badge, Card, EmptyState, ErrorState, LoadingState, ProgressBar, Tabs } from '@/components/ui';
import { PageHeader, PriorityPill, StatCard, StatusPill } from '@/components/common';
import { TaskDetailPanel } from '@/components/tasks/TaskDetailPanel';
import { TASK_STATUSES } from '@/utils/constants';
import { formatDate, daysUntil } from '@/utils/format';
import { useAuth } from '@/context/AuthContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { tasksApi, usersApi } from '@/services';
import type { Task } from '@/types';

type Filter = 'assigned' | 'in_progress' | 'overdue' | 'completed';

export default function MyWorkPage() {
  const { user } = useAuth();
  const [filter, setFilter] = useState<Filter>('assigned');
  const [selected, setSelected] = useState<Task | null>(null);

  const tasks = useQuery((signal) => tasksApi.list({ mine: true, page_size: 200, sort_by: 'due_date', sort_dir: 'asc' }), []);
  const workload = useQuery((signal) => usersApi.workload(user?.id ?? ''), [user?.id], { skip: !user });

  const refresh = useCallback(() => {
    void tasks.refetch();
    void workload.refetch();
  }, [tasks, workload]);
  useRealtimeRefresh(['task:'], refresh);

  const all = tasks.data?.items ?? [];
  const filtered = useMemo(() => {
    switch (filter) {
      case 'in_progress':
        return all.filter((task) => task.status === 'IN_PROGRESS' || task.status === 'IN_REVIEW');
      case 'overdue':
        return all.filter((task) => task.is_overdue);
      case 'completed':
        return all.filter((task) => task.status === 'COMPLETED');
      default:
        return all;
    }
  }, [all, filter]);

  const metrics = workload.data as Record<string, number | boolean> | undefined;

  return (
    <div className="space-y-4">
      <PageHeader title="My work" description="Everything assigned to you, ordered by due date." />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Assigned" value={Number(metrics?.assigned_tasks ?? all.length)} icon={<ListChecks className="h-4 w-4" />} />
        <StatCard label="In progress" value={Number(metrics?.in_progress_tasks ?? 0)} icon={<Clock className="h-4 w-4" />} tone="warning" />
        <StatCard label="Overdue" value={Number(metrics?.overdue_tasks ?? 0)} icon={<CalendarClock className="h-4 w-4" />} tone="danger" />
        <StatCard label="Completed" value={Number(metrics?.completed_tasks ?? 0)} icon={<CheckCircle2 className="h-4 w-4" />} tone="success" />
      </div>

      <Tabs<Filter>
        tabs={[
          { value: 'assigned', label: 'All mine', count: all.length },
          { value: 'in_progress', label: 'Active', count: all.filter((t) => ['IN_PROGRESS', 'IN_REVIEW'].includes(t.status)).length },
          { value: 'overdue', label: 'Overdue', count: all.filter((t) => t.is_overdue).length },
          { value: 'completed', label: 'Completed', count: all.filter((t) => t.status === 'COMPLETED').length },
        ]}
        active={filter}
        onChange={setFilter}
      />

      {tasks.loading && !tasks.data ? (
        <LoadingState label="Loading your tasks…" rows={5} />
      ) : tasks.error ? (
        <ErrorState message={tasks.error.message} onRetry={() => void tasks.refetch()} />
      ) : filtered.length === 0 ? (
        <Card>
          <EmptyState icon={<ListChecks className="h-5 w-5" />} title="Nothing here" description="No tasks match this filter right now." />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((task) => {
            const remaining = daysUntil(task.due_date);
            return (
              <Card key={task.id} className="cursor-pointer p-4 transition hover:shadow-pop" onClick={() => setSelected(task)}>
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{task.title}</p>
                    <p className="mt-0.5 truncate text-[11px] text-slate-500 dark:text-slate-400">
                      {task.project_key} · {task.team_name ?? 'No team'}
                    </p>
                  </div>
                  <StatusPill status={task.status} />
                </div>
                <div className="mt-2 flex flex-wrap items-center gap-1.5">
                  <PriorityPill priority={task.priority} />
                  {task.open_blockers > 0 ? <Badge tone="danger">{task.open_blockers} blocker(s)</Badge> : null}
                  {task.blocked_by_count > 0 ? <Badge tone="warning">{task.blocked_by_count} prerequisite(s)</Badge> : null}
                  {task.is_overdue ? <Badge tone="danger">Overdue</Badge> : null}
                </div>
                <div className="mt-3 space-y-1.5">
                  <ProgressBar value={task.progress} showLabel />
                  <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                    <span>{task.estimated_hours ? `${task.estimated_hours}h est.` : 'No estimate'}</span>
                    <span className={task.is_overdue ? 'font-semibold text-rose-600 dark:text-rose-400' : ''}>
                      {formatDate(task.due_date)}
                      {remaining !== null ? ` · ${remaining < 0 ? `${Math.abs(remaining)}d late` : `${remaining}d left`}` : ''}
                    </span>
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      <TaskDetailPanel task={selected} onClose={() => setSelected(null)} onChanged={refresh} onEdit={() => setSelected(null)} onDelete={() => setSelected(null)} />
      <p className="text-[11px] text-slate-400 dark:text-slate-500">
        Statuses available: {TASK_STATUSES.map((status) => status.label).join(' · ')}
      </p>
    </div>
  );
}
