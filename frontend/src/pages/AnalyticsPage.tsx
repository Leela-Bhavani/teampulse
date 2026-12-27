import { useCallback, useState } from 'react';
import { Download, Users } from 'lucide-react';
import { Badge, Button, Card, EmptyState, ErrorState, LoadingState, ProgressBar, Select, Table, Td, Th } from '@/components/ui';
import { PageHeader, SectionCard, StatCard } from '@/components/common';
import { CompletionTrend, PriorityBars, TaskStatusDonut, TeamProgressChart } from '@/components/charts';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { analyticsApi, projectsApi } from '@/services';
import { formatDate } from '@/utils/format';

export default function AnalyticsPage() {
  const [projectId, setProjectId] = useState('');
  const [days, setDays] = useState(30);

  const dashboard = useQuery((signal) => analyticsApi.dashboard({ days, project_id: projectId || undefined }), [projectId, days]);
  const workload = useQuery((signal) => analyticsApi.workload({ project_id: projectId || undefined }), [projectId]);
  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);

  const refresh = useCallback(() => {
    void dashboard.refetch();
    void workload.refetch();
  }, [dashboard, workload]);
  useRealtimeRefresh(['task:', 'blocker:'], refresh);

  const data = dashboard.data;
  const workloadData = workload.data;

  const exportCsv = () => {
    if (!workloadData) return;
    const header = ['Member', 'Assigned', 'Pending', 'In progress', 'Overdue', 'Completed', 'Remaining hours', 'Progress', 'Overloaded'];
    const rows = workloadData.entries.map((entry) => [
      entry.full_name,
      entry.assigned_tasks,
      entry.pending_tasks,
      entry.in_progress_tasks,
      entry.overdue_tasks,
      entry.completed_tasks,
      entry.estimated_hours,
      entry.progress,
      entry.is_overloaded ? 'yes' : 'no',
    ]);
    const csv = [header, ...rows].map((row) => row.map((cell) => `"${cell}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');
    link.href = url;
    link.download = `teampulse-workload-${new Date().toISOString().slice(0, 10)}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="Analytics"
        description="Every figure on this page is aggregated from PostgreSQL at request time — no cached or hardcoded values."
        actions={
          <>
            <Select value={projectId} onChange={(event) => setProjectId(event.target.value)} aria-label="Scope by project" className="w-52">
              <option value="">All accessible projects</option>
              {(projects.data?.items ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
            <Select value={days} onChange={(event) => setDays(Number(event.target.value))} aria-label="Trend window" className="w-36">
              <option value={14}>14 days</option>
              <option value={30}>30 days</option>
              <option value={60}>60 days</option>
              <option value={90}>90 days</option>
            </Select>
            <Button variant="secondary" icon={<Download className="h-4 w-4" />} onClick={exportCsv} disabled={!workloadData}>
              Export workload
            </Button>
          </>
        }
      />

      {dashboard.loading && !data ? (
        <LoadingState label="Aggregating analytics…" rows={5} />
      ) : dashboard.error ? (
        <ErrorState message={dashboard.error.message} onRetry={() => void dashboard.refetch()} />
      ) : data ? (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Overall progress" value={`${data.metrics.overall_progress ?? 0}%`} hint={`${data.metrics.completed_tasks}/${data.metrics.total_tasks} tasks`} />
            <StatCard label="Completion rate" value={`${data.metrics.completion_rate ?? 0}%`} hint={`${data.metrics.completed_tasks} completed`} tone="success" />
            <StatCard label="Overdue" value={data.metrics.overdue_tasks ?? 0} hint={`${data.metrics.upcoming_deadlines} due within 7 days`} tone="warning" />
            <StatCard label="Blockers" value={data.metrics.open_blockers ?? 0} hint={`${data.metrics.critical_blockers} critical`} tone="danger" />
          </div>

          <div className="grid gap-4 xl:grid-cols-3">
            <SectionCard title="Task completion trend" subtitle={`Created vs completed · ${days} days`} className="xl:col-span-2">
              <CompletionTrend data={data.completion_trend} />
            </SectionCard>
            <SectionCard title="Status distribution" subtitle="Where work currently sits">
              <TaskStatusDonut data={data.task_status_breakdown} />
            </SectionCard>
          </div>

          <div className="grid gap-4 xl:grid-cols-2">
            <SectionCard title="Team progress" subtitle="Weighted completion per team">
              <TeamProgressChart data={data.team_progress} />
            </SectionCard>
            <SectionCard title="Priority distribution" subtitle="Task priority mix">
              <PriorityBars data={data.priority_breakdown} />
            </SectionCard>
          </div>

          <Card>
            <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3.5 dark:border-slate-800">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 dark:text-slate-100">Workload monitoring</h2>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Remaining effort above {workloadData?.threshold_hours ?? 40}h or {workloadData?.threshold_tasks ?? 6} open tasks is flagged.
                  TeamPulse never reassigns work automatically.
                </p>
              </div>
              <Badge tone={workloadData?.overloaded_count ? 'danger' : 'success'}>
                {workloadData?.overloaded_count ?? 0} overloaded
              </Badge>
            </div>
            {workload.loading && !workloadData ? (
              <div className="p-5">
                <LoadingState rows={3} label="Loading workload…" />
              </div>
            ) : !workloadData?.entries.length ? (
              <EmptyState icon={<Users className="h-5 w-5" />} title="No workload data" description="Assign tasks to see distribution." />
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Member</Th>
                    <Th>Teams</Th>
                    <Th>Assigned</Th>
                    <Th>Overdue</Th>
                    <Th>Remaining</Th>
                    <Th>Progress</Th>
                    <Th>Flag</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {workloadData.entries.map((entry) => (
                    <tr key={entry.user_id}>
                      <Td>
                        <span className="text-xs font-medium">{entry.full_name}</span>
                        <p className="text-[10px] text-slate-400">{entry.role?.replace('_', ' ')}</p>
                      </Td>
                      <Td>
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">{(entry.team_names ?? []).join(', ') || '—'}</span>
                      </Td>
                      <Td>{entry.assigned_tasks}</Td>
                      <Td>
                        <span className={entry.overdue_tasks ? 'font-semibold text-rose-600 dark:text-rose-400' : ''}>{entry.overdue_tasks}</span>
                      </Td>
                      <Td>{entry.estimated_hours}h</Td>
                      <Td>
                        <ProgressBar value={entry.progress} showLabel />
                      </Td>
                      <Td>{entry.is_overloaded ? <Badge tone="danger">Overloaded</Badge> : <Badge tone="success">Balanced</Badge>}</Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </Card>

          <SectionCard title="Upcoming deadlines" subtitle="Open tasks due within two weeks">
            {data.upcoming_deadlines.length === 0 ? (
              <p className="text-xs text-slate-500 dark:text-slate-400">Nothing due in the next two weeks.</p>
            ) : (
              <Table>
                <thead>
                  <tr>
                    <Th>Task</Th>
                    <Th>Project</Th>
                    <Th>Assignee</Th>
                    <Th>Due</Th>
                    <Th>Days left</Th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {data.upcoming_deadlines.map((item) => (
                    <tr key={item.task_id}>
                      <Td>{item.title}</Td>
                      <Td>
                        <span className="text-xs text-slate-500 dark:text-slate-400">{item.project_name}</span>
                      </Td>
                      <Td>{item.assignee ?? 'Unassigned'}</Td>
                      <Td>{formatDate(item.due_date)}</Td>
                      <Td>
                        <Badge tone={item.days_left <= 2 ? 'danger' : item.days_left <= 5 ? 'warning' : 'neutral'}>{item.days_left}d</Badge>
                      </Td>
                    </tr>
                  ))}
                </tbody>
              </Table>
            )}
          </SectionCard>
        </>
      ) : null}
    </div>
  );
}
