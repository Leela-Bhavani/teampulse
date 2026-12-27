import { useCallback, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import {
  Activity,
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Flag,
  GitBranch,
  OctagonAlert,
  Plus,
  Target,
  Users,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Modal,
  ProgressBar,
  Select,
  Tabs,
  Textarea,
} from '@/components/ui';
import { HealthPill, PageHeader, PriorityPill, ProjectStatusPill, SectionCard, StatCard, StatusPill } from '@/components/common';
import { KanbanBoard } from '@/components/tasks/KanbanBoard';
import { TaskDetailPanel } from '@/components/tasks/TaskDetailPanel';
import { TaskFormModal } from '@/components/tasks/TaskFormModal';
import { BlockerFormModal } from '@/components/blockers/BlockerFormModal';
import { ProjectCodePanel } from '@/components/github/ProjectCodePanel';
import { BlockerStatusPill } from '@/components/common';
import { formatDate, timeAgo } from '@/utils/format';
import { canManageProject, canPlanTasks } from '@/utils/permissions';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { activityApi, blockersApi, projectsApi, tasksApi, teamsApi } from '@/services';
import { ApiError } from '@/services/api';
import type { Milestone, Task, TaskBoard, TaskStatus } from '@/types';

type Tab = 'overview' | 'board' | 'teams' | 'blockers' | 'code' | 'activity';

export default function ProjectDetailPage() {
  const { projectId = '' } = useParams();
  const { user } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>('overview');
  const [taskFormOpen, setTaskFormOpen] = useState(false);
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [selectedTask, setSelectedTask] = useState<Task | null>(null);
  const [deletingTask, setDeletingTask] = useState<Task | null>(null);
  const [blockerFormOpen, setBlockerFormOpen] = useState(false);
  const [milestoneOpen, setMilestoneOpen] = useState(false);
  const [milestoneDraft, setMilestoneDraft] = useState({ name: '', due_date: '', description: '' });
  const [busy, setBusy] = useState(false);

  const project = useQuery((signal) => projectsApi.get(projectId), [projectId]);
  const board = useQuery((signal) => tasksApi.board(projectId), [projectId]);
  const teams = useQuery((signal) => teamsApi.list({ project_id: projectId }), [projectId]);
  const milestones = useQuery((signal) => projectsApi.milestones(projectId), [projectId]);
  const blockers = useQuery((signal) => blockersApi.list({ project_id: projectId, open_only: true }), [projectId]);
  const activity = useQuery((signal) => activityApi.feed({ project_id: projectId, limit: 40 }), [projectId]);
  const risks = useQuery((signal) => tasksApi.dependencyRisks(projectId), [projectId]);

  const refreshAll = useCallback(() => {
    void project.refetch();
    void board.refetch();
    void teams.refetch();
    void blockers.refetch();
    void activity.refetch();
    void risks.refetch();
  }, [project, board, teams, blockers, activity, risks]);

  useRealtimeRefresh(['task:', 'blocker:', 'team:', 'project:', 'milestone:'], refreshAll);

  const detail = project.data;
  const canPlan = canPlanTasks(user);
  const isManager = canManageProject(user, detail);

  const taskCounts = useMemo(() => {
    const columns = (board.data as TaskBoard | null)?.columns;
    if (!columns) return { total: 0, done: 0 };
    const all = (Object.values(columns) as Task[][]).flat();
    return { total: all.length, done: all.filter((task) => task.status === 'COMPLETED').length };
  }, [board.data]);

  const saveTask = async (payload: Record<string, unknown>) => {
    if (editingTask) {
      await tasksApi.update(editingTask.id, payload);
      toast.success('Task updated');
    } else {
      await tasksApi.create(payload);
      toast.success('Task created');
    }
    refreshAll();
  };

  const moveTask = async (task: Task, status: TaskStatus, position: number) => {
    try {
      await tasksApi.move(task.id, status, position);
      toast.success('Task moved', `${task.title} → ${status.replace('_', ' ').toLowerCase()}`);
      await board.refetch();
      await project.refetch();
    } catch (error) {
      toast.error('Could not move task', (error as ApiError).message);
    }
  };

  const deleteTask = async () => {
    if (!deletingTask) return;
    setBusy(true);
    try {
      await tasksApi.remove(deletingTask.id);
      toast.success('Task deleted');
      setDeletingTask(null);
      setSelectedTask(null);
      refreshAll();
    } catch (error) {
      toast.error('Could not delete task', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const createMilestone = async () => {
    if (!milestoneDraft.name || !milestoneDraft.due_date) {
      toast.error('Milestone needs a name and a due date');
      return;
    }
    setBusy(true);
    try {
      await projectsApi.createMilestone(projectId, milestoneDraft);
      toast.success('Milestone added');
      setMilestoneOpen(false);
      setMilestoneDraft({ name: '', due_date: '', description: '' });
      await milestones.refetch();
      await project.refetch();
    } catch (error) {
      toast.error('Could not add milestone', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const toggleMilestone = async (milestone: Milestone) => {
    try {
      await projectsApi.updateMilestone(projectId, milestone.id, {
        status: milestone.status === 'COMPLETED' ? 'IN_PROGRESS' : 'COMPLETED',
      });
      await milestones.refetch();
      await project.refetch();
    } catch (error) {
      toast.error('Could not update milestone', (error as ApiError).message);
    }
  };

  if (project.loading && !detail) return <LoadingState label="Loading project…" rows={6} />;
  if (project.error) return <ErrorState message={project.error.message} onRetry={() => void project.refetch()} />;
  if (!detail) return null;

  const health = detail.health;

  return (
    <div className="space-y-4">
      <Link to="/projects" className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200">
        <ArrowLeft className="h-3.5 w-3.5" /> All projects
      </Link>

      <PageHeader
        title={detail.name}
        description={detail.description ?? undefined}
        actions={
          <>
            <Badge tone="brand">{detail.key}</Badge>
            <ProjectStatusPill status={detail.status} />
            <HealthPill status={health.status} score={health.score} />
            {canPlan ? (
              <Button size="sm" icon={<Plus className="h-4 w-4" />} onClick={() => { setEditingTask(null); setTaskFormOpen(true); }}>
                New task
              </Button>
            ) : null}
            <Button size="sm" variant="secondary" icon={<OctagonAlert className="h-4 w-4" />} onClick={() => setBlockerFormOpen(true)}>
              Report blocker
            </Button>
          </>
        }
      />

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Progress" value={`${detail.progress}%`} hint={`${detail.completed_tasks}/${detail.task_count} tasks completed`} icon={<Target className="h-4 w-4" />} />
        <StatCard label="Teams" value={teams.data?.length ?? 0} hint={`${teams.data?.reduce((sum, team) => sum + team.member_count, 0) ?? 0} contributors`} icon={<Users className="h-4 w-4" />} tone="neutral" />
        <StatCard label="Open blockers" value={blockers.data?.total ?? 0} hint={`${health.metrics.critical_blockers ?? 0} critical`} icon={<OctagonAlert className="h-4 w-4" />} tone="danger" />
        <StatCard
          label="Timeline"
          value={detail.days_remaining < 0 ? `${Math.abs(detail.days_remaining)}d late` : `${detail.days_remaining}d left`}
          hint={`Due ${formatDate(detail.deadline)}`}
          icon={<CalendarDays className="h-4 w-4" />}
          tone={detail.days_remaining < 0 ? 'danger' : 'warning'}
        />
      </div>

      <Tabs<Tab>
        tabs={[
          { value: 'overview', label: 'Overview' },
          { value: 'board', label: 'Kanban', count: taskCounts.total },
          { value: 'teams', label: 'Teams', count: teams.data?.length ?? 0 },
          { value: 'blockers', label: 'Blockers', count: blockers.data?.total ?? 0 },
          { value: 'code', label: 'Code activity' },
          { value: 'activity', label: 'Activity' },
        ]}
        active={tab}
        onChange={setTab}
      />

      {tab === 'overview' ? (
        <div className="grid gap-4 xl:grid-cols-3">
          <div className="space-y-4 xl:col-span-2">
            <SectionCard title="Health assessment" subtitle="Deterministic rules evaluated by the backend on every request">
              <div className="flex flex-wrap items-center gap-2">
                <HealthPill status={health.status} score={health.score} />
                <span className="text-xs text-slate-500 dark:text-slate-400">
                  Progress {health.metrics.progress ?? 0}% vs {health.metrics.expected_progress ?? 0}% expected for today
                </span>
              </div>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Why</p>
                  <ul className="mt-1 space-y-1">
                    {health.reasons.map((reason) => (
                      <li key={reason} className="flex gap-1.5 text-xs text-slate-600 dark:text-slate-300">
                        <span className="mt-1 h-1 w-1 shrink-0 rounded-full bg-slate-400" />
                        {reason}
                      </li>
                    ))}
                  </ul>
                </div>
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">Recommended actions</p>
                  <ul className="mt-1 space-y-1">
                    {health.recommendations.map((item) => (
                      <li key={item} className="flex gap-1.5 text-xs text-slate-600 dark:text-slate-300">
                        <CheckCircle2 className="mt-0.5 h-3 w-3 shrink-0 text-emerald-500" />
                        {item}
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
              <dl className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  ['Overdue', health.metrics.overdue_tasks ?? 0],
                  ['Blocked tasks', health.metrics.blocked_tasks ?? 0],
                  ['Dependency delays', health.metrics.dependency_delays ?? 0],
                  ['Schedule variance', `${health.metrics.schedule_variance ?? 0}pts`],
                ].map(([label, value]) => (
                  <div key={String(label)} className="rounded-lg border border-slate-100 px-2.5 py-2 dark:border-slate-800">
                    <dt className="text-[10px] uppercase tracking-wide text-slate-500 dark:text-slate-400">{label}</dt>
                    <dd className="text-sm font-semibold text-slate-800 dark:text-slate-100">{value}</dd>
                  </div>
                ))}
              </dl>
            </SectionCard>

            <SectionCard
              title="Milestones"
              subtitle="Delivery checkpoints tracked against the project deadline"
              action={
                isManager ? (
                  <Button size="sm" variant="secondary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => setMilestoneOpen(true)}>
                    Add
                  </Button>
                ) : null
              }
            >
              {milestones.loading ? (
                <LoadingState rows={2} label="Loading milestones…" />
              ) : !milestones.data?.length ? (
                <EmptyState icon={<Flag className="h-5 w-5" />} title="No milestones yet" description="Add checkpoints to track delivery against the plan." />
              ) : (
                <ul className="space-y-2">
                  {milestones.data.map((milestone) => (
                    <li key={milestone.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{milestone.name}</p>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">
                          Due {formatDate(milestone.due_date)} · {milestone.status.replace('_', ' ').toLowerCase()}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge tone={milestone.status === 'COMPLETED' ? 'success' : milestone.status === 'MISSED' ? 'danger' : 'neutral'}>
                          {milestone.status.replace('_', ' ')}
                        </Badge>
                        {isManager ? (
                          <Button variant="ghost" size="sm" onClick={() => void toggleMilestone(milestone)}>
                            {milestone.status === 'COMPLETED' ? 'Reopen' : 'Complete'}
                          </Button>
                        ) : null}
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard title="Dependency risks" subtitle="Tasks waiting on a delayed prerequisite">
              {!risks.data?.length ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">No delayed prerequisites detected.</p>
              ) : (
                <ul className="space-y-2">
                  {risks.data.map((risk, index) => (
                    <li key={index} className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
                      <p className="font-semibold">{String(risk.task_title)}</p>
                      <p className="mt-0.5 flex items-center gap-1">
                        <GitBranch className="h-3 w-3" /> waiting on {String(risk.prerequisite_title)} · due {formatDate(String(risk.prerequisite_due_date))}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </div>

          <div className="space-y-4">
            <SectionCard title="Details">
              <dl className="space-y-3">
                <div className="flex items-center justify-between">
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Project manager</dt>
                  <dd className="text-xs font-medium text-slate-800 dark:text-slate-200">{detail.manager.full_name}</dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Priority</dt>
                  <dd><PriorityPill priority={detail.priority} /></dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Start date</dt>
                  <dd className="text-xs font-medium text-slate-800 dark:text-slate-200">{formatDate(detail.start_date)}</dd>
                </div>
                <div className="flex items-center justify-between">
                  <dt className="text-xs text-slate-500 dark:text-slate-400">Deadline</dt>
                  <dd className="text-xs font-medium text-slate-800 dark:text-slate-200">{formatDate(detail.deadline)}</dd>
                </div>
                <div>
                  <dt className="mb-1 text-xs text-slate-500 dark:text-slate-400">Weighted progress</dt>
                  <dd><ProgressBar value={detail.progress} showLabel /></dd>
                </div>
              </dl>
            </SectionCard>

            <SectionCard title="Teams" subtitle={`${teams.data?.length ?? 0} team(s) on this project`}>
              {!teams.data?.length ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">No teams created yet.</p>
              ) : (
                <ul className="space-y-2">
                  {teams.data.map((team) => (
                    <li key={team.id}>
                      <Link to={`/teams/${team.id}`} className="block rounded-lg border border-slate-200 px-3 py-2 transition hover:border-brand-300 dark:border-slate-800 dark:hover:border-brand-700">
                        <div className="flex items-center justify-between gap-2">
                          <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{team.name}</p>
                          <span className="shrink-0 text-[11px] text-slate-500 dark:text-slate-400">{team.progress}%</span>
                        </div>
                        <p className="mt-0.5 text-[10px] text-slate-500 dark:text-slate-400">
                          {team.member_count} members · {team.completed_tasks}/{team.task_count} tasks
                        </p>
                        <ProgressBar value={team.progress} className="mt-1.5" />
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>

            <SectionCard title="Open blockers">
              {!blockers.data?.items.length ? (
                <p className="text-xs text-slate-500 dark:text-slate-400">No open blockers. 🎉</p>
              ) : (
                <ul className="space-y-2">
                  {blockers.data.items.slice(0, 5).map((blocker) => (
                    <li key={blocker.id} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-100">{blocker.title}</p>
                        <BlockerStatusPill status={blocker.status} />
                      </div>
                      <p className="mt-0.5 text-[10px] text-slate-500 dark:text-slate-400">
                        {blocker.severity} · {blocker.reported_by.full_name} · {timeAgo(blocker.created_at)}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </div>
        </div>
      ) : null}

      {tab === 'board' ? (
        board.loading && !board.data ? (
          <LoadingState label="Loading board…" rows={4} />
        ) : board.error ? (
          <ErrorState message={board.error.message} onRetry={() => void board.refetch()} />
        ) : (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
              <p>Drag cards between columns — the status change is persisted in PostgreSQL.</p>
              <div className="flex items-center gap-2">
                {canPlan ? (
                  <Button size="sm" variant="secondary" icon={<Plus className="h-3.5 w-3.5" />} onClick={() => { setEditingTask(null); setTaskFormOpen(true); }}>
                    Add task
                  </Button>
                ) : null}
              </div>
            </div>
            <KanbanBoard board={board.data} onOpenTask={setSelectedTask} onMove={moveTask} canDrag={Boolean(user)} />
          </div>
        )
      ) : null}

      {tab === 'teams' ? (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {(teams.data ?? []).map((team) => (
            <Card key={team.id} className="p-4">
              <div className="flex items-start justify-between">
                <div>
                  <Link to={`/teams/${team.id}`} className="text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-slate-100">
                    {team.name}
                  </Link>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{team.description || 'No description'}</p>
                </div>
                <Badge tone="neutral">{team.member_count} members</Badge>
              </div>
              <div className="mt-3 space-y-2 text-xs text-slate-600 dark:text-slate-300">
                <div className="flex items-center justify-between">
                  <span>Lead</span>
                  <span className="font-medium">{team.leader?.full_name ?? 'Unassigned'}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Tasks completed</span>
                  <span className="font-medium">{team.completed_tasks}/{team.task_count}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Open blockers</span>
                  <span className={`font-medium ${team.open_blockers ? 'text-rose-600 dark:text-rose-400' : ''}`}>{team.open_blockers}</span>
                </div>
                <ProgressBar value={team.progress} showLabel />
              </div>
            </Card>
          ))}
          {!teams.data?.length ? (
            <Card className="md:col-span-2 xl:col-span-3">
              <EmptyState icon={<Users className="h-5 w-5" />} title="No teams yet" description="Project managers can create teams from the Teams page." />
            </Card>
          ) : null}
        </div>
      ) : null}

      {tab === 'blockers' ? (
        <Card>
          {!blockers.data?.items.length ? (
            <EmptyState icon={<OctagonAlert className="h-5 w-5" />} title="No open blockers" description="Report a blocker when work is impeded." action={<Button size="sm" onClick={() => setBlockerFormOpen(true)}>Report blocker</Button>} />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {blockers.data.items.map((blocker) => (
                <li key={blocker.id} className="flex flex-wrap items-center justify-between gap-2 px-5 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-slate-800 dark:text-slate-100">{blocker.title}</p>
                    <p className="text-[11px] text-slate-500 dark:text-slate-400">
                      {blocker.severity} · reported by {blocker.reported_by.full_name} · {timeAgo(blocker.created_at)}
                      {blocker.task_title ? ` · ${blocker.task_title}` : ''}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <BlockerStatusPill status={blocker.status} />
                    <Link to="/blockers" className="text-xs font-medium text-brand-600 hover:underline dark:text-brand-300">
                      Manage
                    </Link>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      {tab === 'code' ? (
        <ProjectCodePanel projectId={projectId} canSync={canManageProject(user, detail)} />
      ) : null}

      {tab === 'activity' ? (
        <Card>
          {activity.loading ? (
            <LoadingState rows={4} label="Loading activity…" />
          ) : !activity.data?.length ? (
            <EmptyState icon={<Activity className="h-5 w-5" />} title="No activity recorded" />
          ) : (
            <ul className="divide-y divide-slate-100 dark:divide-slate-800">
              {activity.data.map((entry) => (
                <li key={entry.id} className="flex items-start gap-3 px-5 py-3">
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-brand-500" />
                  <div className="min-w-0 flex-1">
                    <p className="text-xs text-slate-700 dark:text-slate-300">{entry.summary}</p>
                    <p className="mt-0.5 text-[10px] text-slate-400">
                      {entry.action} · {entry.actor?.full_name ?? 'System'} · {timeAgo(entry.created_at)}
                    </p>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      ) : null}

      <TaskFormModal
        open={taskFormOpen}
        onClose={() => setTaskFormOpen(false)}
        onSubmit={saveTask}
        projects={detail ? [detail] : []}
        defaultProjectId={projectId}
        task={editingTask}
      />

      <TaskDetailPanel
        task={selectedTask}
        onClose={() => setSelectedTask(null)}
        onChanged={refreshAll}
        onEdit={(task) => {
          setEditingTask(task);
          setSelectedTask(null);
          setTaskFormOpen(true);
        }}
        onDelete={(task) => setDeletingTask(task)}
      />

      <BlockerFormModal
        open={blockerFormOpen}
        onClose={() => setBlockerFormOpen(false)}
        projects={detail ? [detail] : []}
        defaultProjectId={projectId}
        onSubmit={async (payload) => {
          await blockersApi.create(payload);
          toast.success('Blocker reported');
          refreshAll();
        }}
      />

      <Modal
        open={milestoneOpen}
        onClose={() => setMilestoneOpen(false)}
        title="Add milestone"
        description="Milestones appear on the project overview and activity feed."
        footer={
          <>
            <Button variant="secondary" onClick={() => setMilestoneOpen(false)} disabled={busy}>
              Cancel
            </Button>
            <Button onClick={() => void createMilestone()} loading={busy}>
              Add milestone
            </Button>
          </>
        }
      >
        <div className="space-y-3">
          <Field label="Name" required htmlFor="milestone-name">
            <Input id="milestone-name" value={milestoneDraft.name} onChange={(event) => setMilestoneDraft((d) => ({ ...d, name: event.target.value }))} placeholder="Catalogue service GA" />
          </Field>
          <Field label="Due date" required htmlFor="milestone-due">
            <Input id="milestone-due" type="date" value={milestoneDraft.due_date} onChange={(event) => setMilestoneDraft((d) => ({ ...d, due_date: event.target.value }))} />
          </Field>
          <Field label="Description" htmlFor="milestone-description">
            <Textarea id="milestone-description" rows={2} value={milestoneDraft.description} onChange={(event) => setMilestoneDraft((d) => ({ ...d, description: event.target.value }))} />
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(deletingTask)}
        title="Delete task?"
        description={`"${deletingTask?.title ?? ''}" will be permanently removed.`}
        confirmLabel="Delete task"
        onConfirm={() => void deleteTask()}
        onCancel={() => setDeletingTask(null)}
        loading={busy}
      />

      {selectedTask ? (
        <div className="hidden">
          <StatusPill status={selectedTask.status} />
        </div>
      ) : null}
    </div>
  );
}
