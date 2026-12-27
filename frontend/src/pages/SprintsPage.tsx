import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Bar,
  BarChart,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { CalendarRange, ChevronRight, Play, Plus, Square, Trash2, Undo2 } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Field,
  Input,
  LoadingState,
  Modal,
  ProgressBar,
  Select,
  Table,
  Td,
  Textarea,
  Th,
} from '@/components/ui';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { useQuery } from '@/hooks/useQuery';
import { projectsApi, sprintsApi } from '@/services';
import { ApiError } from '@/services/api';
import type { Backlog, Sprint, SprintStatus, Velocity } from '@/types';
import { daysUntil, formatDate } from '@/utils/format';

const STATUS_TONE: Record<SprintStatus, 'success' | 'brand' | 'neutral'> = {
  ACTIVE: 'success',
  PLANNED: 'brand',
  COMPLETED: 'neutral',
};

const EMPTY_FORM = {
  name: '',
  goal: '',
  start_date: '',
  end_date: '',
  capacity_hours: '',
};

export default function SprintsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [projectId, setProjectId] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [createOpen, setCreateOpen] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [completing, setCompleting] = useState<Sprint | null>(null);
  const [deleting, setDeleting] = useState<Sprint | null>(null);
  const [selectedTasks, setSelectedTasks] = useState<string[]>([]);

  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);
  const canPlan = user?.role === 'ADMIN' || user?.role === 'PROJECT_MANAGER' || user?.role === 'TEAM_LEADER';

  useEffect(() => {
    if (!projectId && projects.data?.items.length) setProjectId(projects.data.items[0].id);
  }, [projects.data, projectId]);

  const sprints = useQuery((signal) => sprintsApi.list(projectId), [projectId], { skip: !projectId });
  const backlog = useQuery((signal) => sprintsApi.backlog(projectId), [projectId], { skip: !projectId });
  const velocity = useQuery((signal) => sprintsApi.velocity(projectId), [projectId], { skip: !projectId });
  const detail = useQuery((signal) => sprintsApi.get(selectedId), [selectedId], { skip: !selectedId });

  const rows = sprints.data ?? [];
  const active = useMemo(() => rows.find((sprint) => sprint.status === 'ACTIVE') ?? null, [rows]);
  const current = detail.data ?? active ?? rows[0] ?? null;

  useEffect(() => {
    if (!selectedId && rows.length) setSelectedId(rows[0].id);
  }, [rows, selectedId]);

  const refreshAll = useCallback(() => {
    void sprints.refetch();
    void backlog.refetch();
    void velocity.refetch();
    if (selectedId) void detail.refetch();
  }, [sprints, backlog, velocity, detail, selectedId]);

  useRealtimeRefresh(['sprint:', 'task:'], refreshAll);

  const createSprint = async () => {
    if (!projectId) return;
    setSaving(true);
    try {
      await sprintsApi.create(projectId, {
        name: form.name,
        goal: form.goal || null,
        start_date: form.start_date,
        end_date: form.end_date,
        capacity_hours: form.capacity_hours ? Number(form.capacity_hours) : null,
      });
      toast.success('Sprint created', `“${form.name}” is ready to be planned`);
      setCreateOpen(false);
      setForm(EMPTY_FORM);
      refreshAll();
    } catch (error) {
      toast.error('Could not create sprint', (error as ApiError).message);
    } finally {
      setSaving(false);
    }
  };

  const runAction = async (sprint: Sprint, action: 'activate' | 'complete') => {
    setBusyId(sprint.id);
    try {
      if (action === 'activate') {
        await sprintsApi.activate(sprint.id);
        toast.success('Sprint started', `Committed points snapshotted for “${sprint.name}”`);
      }
      refreshAll();
    } catch (error) {
      toast.error('Action failed', (error as ApiError).message);
    } finally {
      setBusyId(null);
    }
  };

  const completeSprint = async () => {
    if (!completing) return;
    setBusyId(completing.id);
    try {
      const result = await sprintsApi.complete(completing.id);
      toast.success(
        'Sprint completed',
        `${result.completed_tasks} done · ${result.carried_over_tasks} returned to the backlog`,
      );
      setCompleting(null);
      refreshAll();
    } catch (error) {
      toast.error('Could not complete sprint', (error as ApiError).message);
    } finally {
      setBusyId(null);
    }
  };

  const removeSprint = async () => {
    if (!deleting) return;
    setBusyId(deleting.id);
    try {
      await sprintsApi.remove(deleting.id);
      toast.success('Sprint deleted', 'Its tasks went back to the backlog');
      setDeleting(null);
      setSelectedId('');
      refreshAll();
    } catch (error) {
      toast.error('Could not delete sprint', (error as ApiError).message);
    } finally {
      setBusyId(null);
    }
  };

  const addToSprint = async () => {
    if (!current || !selectedTasks.length) return;
    setBusyId(current.id);
    try {
      const result = await sprintsApi.assign(current.id, selectedTasks);
      toast.success('Backlog updated', `${result.moved} task(s) added to “${current.name}”`);
      setSelectedTasks([]);
      refreshAll();
    } catch (error) {
      toast.error('Could not add tasks', (error as ApiError).message);
    } finally {
      setBusyId(null);
    }
  };

  const removeFromSprint = async (taskId: string) => {
    if (!current) return;
    try {
      await sprintsApi.removeTask(current.id, taskId);
      toast.success('Task returned to the backlog');
      refreshAll();
    } catch (error) {
      toast.error('Could not remove task', (error as ApiError).message);
    }
  };

  const burndownData = current?.burndown?.points ?? [];
  // the API only reports closed sprints here, so every bar is real velocity
  const velocityData = (velocity.data?.sprints ?? []).map((sprint) => ({
    name: sprint.name.replace(/^.*Sprint\s*/i, 'S'),
    committed: sprint.committed_points,
    completed: sprint.completed_points,
  }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Sprints</h1>
          <p className="mt-1 text-sm text-slate-500 dark:text-slate-400">
            Time-boxed delivery with backlog planning, burndown and velocity — scope is measured in task points.
          </p>
        </div>
        <div className="flex items-end gap-2">
          <Field label="Project" htmlFor="sprint-project">
            <Select
              id="sprint-project"
              value={projectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                setSelectedId('');
              }}
              className="min-w-[220px]"
            >
              {(projects.data?.items ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
          </Field>
          {canPlan ? (
            <Button onClick={() => setCreateOpen(true)} disabled={!projectId}>
              <Plus className="h-4 w-4" /> New sprint
            </Button>
          ) : null}
        </div>
      </div>

      {sprints.loading && !rows.length ? <LoadingState label="Loading sprints…" /> : null}
      {sprints.error ? <ErrorState message={sprints.error.message} onRetry={() => void sprints.refetch()} /> : null}

      {!sprints.loading && !rows.length ? (
        <Card className="p-6">
          <EmptyState
            icon={<CalendarRange className="h-6 w-6" />}
            title="No sprints yet"
            description="Create a sprint, add tasks from the backlog and start it to track burndown."
            action={canPlan ? <Button onClick={() => setCreateOpen(true)}>Create the first sprint</Button> : undefined}
          />
        </Card>
      ) : null}

      {rows.length ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader title="Sprint pipeline" subtitle="Active sprint is unique per project" />
            <div className="divide-y divide-slate-100 dark:divide-slate-800">
              {rows.map((sprint) => (
                <button
                  key={sprint.id}
                  type="button"
                  onClick={() => setSelectedId(sprint.id)}
                  className={`flex w-full items-center gap-4 px-5 py-3 text-left transition hover:bg-slate-50 dark:hover:bg-slate-800/60 ${
                    current?.id === sprint.id ? 'bg-brand-50/60 dark:bg-brand-950/30' : ''
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="truncate text-sm font-medium text-slate-900 dark:text-slate-100">{sprint.name}</span>
                      <Badge tone={STATUS_TONE[sprint.status]}>{sprint.status.toLowerCase()}</Badge>
                      {sprint.status === 'ACTIVE' ? (
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          {sprint.days_remaining} day(s) left
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-0.5 truncate text-xs text-slate-500 dark:text-slate-400">
                      {formatDate(sprint.start_date)} → {formatDate(sprint.end_date)} · {sprint.task_count} tasks ·{' '}
                      {sprint.total_points} pts
                    </p>
                    <div className="mt-2 max-w-md">
                      <ProgressBar value={sprint.progress} showLabel />
                    </div>
                  </div>
                  <ChevronRight className="h-4 w-4 shrink-0 text-slate-400" />
                </button>
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader title="Velocity" subtitle="Committed vs completed points" />
            <div className="px-3 pb-4">
              {velocityData.length ? (
                <ResponsiveContainer width="100%" height={210}>
                  <BarChart data={velocityData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} stroke="#94a3b8" />
                    <YAxis tick={{ fontSize: 11 }} stroke="#94a3b8" />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar dataKey="committed" name="Committed" fill="#c7d2fe" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="completed" name="Completed" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <p className="px-2 py-6 text-center text-xs text-slate-500 dark:text-slate-400">
                  Velocity appears after the first sprint is completed.
                </p>
              )}
              {velocity.data?.completed_sprints ? (
                <p className="px-2 text-[11px] text-slate-500 dark:text-slate-400">
                  Average {velocity.data.average_completed_points} pts per sprint ·{' '}
                  {velocity.data.average_completion_rate}% completion rate
                </p>
              ) : null}
            </div>
          </Card>
        </div>
      ) : null}

      {current ? (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader
              title={current.name}
              subtitle={current.goal ?? 'No goal recorded'}
              action={
                <div className="flex flex-wrap gap-2">
                  {canPlan && current.status === 'PLANNED' ? (
                    <Button
                      size="sm"
                      onClick={() => void runAction(current, 'activate')}
                      loading={busyId === current.id}
                    >
                      <Play className="h-4 w-4" /> Start sprint
                    </Button>
                  ) : null}
                  {canPlan && current.status === 'ACTIVE' ? (
                    <Button size="sm" variant="secondary" onClick={() => setCompleting(current)}>
                      <Square className="h-4 w-4" /> Complete
                    </Button>
                  ) : null}
                  {canPlan && current.status !== 'ACTIVE' ? (
                    <Button size="sm" variant="ghost" onClick={() => setDeleting(current)}>
                      <Trash2 className="h-4 w-4" /> Delete
                    </Button>
                  ) : null}
                </div>
              }
            />
            <div className="grid gap-3 px-5 pb-4 sm:grid-cols-4">
              {[
                { label: 'Committed', value: `${current.committed_points ?? current.total_points} pts` },
                { label: 'Completed', value: `${current.completed_points ?? 0} pts` },
                { label: 'Remaining', value: `${current.remaining_points} pts` },
                { label: 'Progress', value: `${current.progress}%` },
              ].map((stat) => (
                <div key={stat.label} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                  <p className="text-[10px] uppercase tracking-wide text-slate-400">{stat.label}</p>
                  <p className="text-sm font-semibold text-slate-900 dark:text-slate-100">{stat.value}</p>
                </div>
              ))}
            </div>
            {current.status === 'ACTIVE' && burndownData.length ? (
              <div className="px-3 pb-5">
                <p className="px-2 pb-2 text-xs font-medium text-slate-600 dark:text-slate-300">
                  Burndown — remaining points vs ideal
                  {current.burndown && !current.burndown.on_track ? (
                    <span className="ml-2 text-rose-600 dark:text-rose-400">behind ideal pace</span>
                  ) : null}
                </p>
                <ResponsiveContainer width="100%" height={230}>
                  <LineChart data={burndownData} margin={{ top: 8, right: 12, left: -18, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                    <XAxis
                      dataKey="date"
                      tick={{ fontSize: 10 }}
                      stroke="#94a3b8"
                      tickFormatter={(value: string) => value.slice(5)}
                    />
                    <YAxis tick={{ fontSize: 11 }} stroke="#94a3b8" />
                    <Tooltip />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Line type="monotone" dataKey="remaining_points" name="Actual" stroke="#4f46e5" strokeWidth={2} dot={false} />
                    <Line
                      type="monotone"
                      dataKey="ideal_points"
                      name="Ideal"
                      stroke="#94a3b8"
                      strokeDasharray="5 4"
                      strokeWidth={1.5}
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            ) : null}
            <div className="border-t border-slate-100 px-5 py-3 dark:border-slate-800">
              <p className="text-xs font-medium text-slate-600 dark:text-slate-300">Sprint tasks</p>
              {(detail.data?.tasks ?? current.tasks ?? []).length ? (
                <Table>
                  <thead>
                    <tr>
                      <Th>Task</Th>
                      <Th>Status</Th>
                      <Th>Priority</Th>
                      <Th>Assignee</Th>
                      <Th>Due</Th>
                      <Th>Pts</Th>
                      <Th> </Th>
                    </tr>
                  </thead>
                  <tbody>
                    {(detail.data?.tasks ?? current.tasks ?? []).map((task) => (
                      <tr key={task.id}>
                        <Td>{task.title}</Td>
                        <Td>
                          <Badge tone={task.status === 'COMPLETED' ? 'success' : 'neutral'}>
                            {task.status.replace('_', ' ').toLowerCase()}
                          </Badge>
                        </Td>
                        <Td>{task.priority.toLowerCase()}</Td>
                        <Td>{task.assignee_name ?? '—'}</Td>
                        <Td>{formatDate(task.due_date)}</Td>
                        <Td>{task.weight}</Td>
                        <Td>
                          {canPlan && current.status !== 'COMPLETED' ? (
                            <button
                              type="button"
                              onClick={() => void removeFromSprint(task.id)}
                              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-rose-600 dark:text-slate-400"
                            >
                              <Undo2 className="h-3 w-3" /> backlog
                            </button>
                          ) : null}
                        </Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              ) : (
                <p className="py-4 text-center text-xs text-slate-500 dark:text-slate-400">
                  No tasks in this sprint yet — add some from the backlog.
                </p>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader
              title="Backlog"
              subtitle={`${backlog.data?.total ?? 0} unscheduled task(s) · ${backlog.data?.open_points ?? 0} open pts`}
              action={
                canPlan && current.status !== 'COMPLETED' ? (
                  <Button size="sm" onClick={() => void addToSprint()} disabled={!selectedTasks.length || busyId === current.id}>
                    Add {selectedTasks.length || ''}
                  </Button>
                ) : undefined
              }
            />
            <div className="max-h-[420px] space-y-1 overflow-y-auto px-4 pb-4">
              {(backlog.data?.tasks ?? []).length ? (
                (backlog.data?.tasks ?? []).map((task) => (
                  <label
                    key={task.id}
                    className="flex cursor-pointer items-start gap-2 rounded-lg px-2 py-1.5 text-xs hover:bg-slate-50 dark:hover:bg-slate-800/60"
                  >
                    <input
                      type="checkbox"
                      className="mt-0.5"
                      checked={selectedTasks.includes(task.id)}
                      onChange={(event) =>
                        setSelectedTasks((current) =>
                          event.target.checked
                            ? [...current, task.id]
                            : current.filter((id) => id !== task.id),
                        )
                      }
                    />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-medium text-slate-700 dark:text-slate-200">{task.title}</span>
                      <span className="text-[11px] text-slate-500 dark:text-slate-400">
                        {task.priority.toLowerCase()} · {task.weight} pts · due in {daysUntil(task.due_date) ?? '—'}d
                      </span>
                    </span>
                  </label>
                ))
              ) : (
                <p className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
                  Backlog is empty — every task is already scheduled.
                </p>
              )}
            </div>
          </Card>
        </div>
      ) : null}

      <Modal
        open={createOpen}
        onClose={() => setCreateOpen(false)}
        title="New sprint"
        description="A sprint is a time box; only one may be active in a project at a time."
        footer={
          <>
            <Button variant="secondary" onClick={() => setCreateOpen(false)}>
              Cancel
            </Button>
            <Button onClick={() => void createSprint()} loading={saving} disabled={!form.name || !form.start_date || !form.end_date}>
              Create sprint
            </Button>
          </>
        }
      >
        <div className="space-y-3.5">
          <Field label="Name" required htmlFor="sprint-name">
            <Input
              id="sprint-name"
              value={form.name}
              onChange={(event) => setForm((f) => ({ ...f, name: event.target.value }))}
              placeholder="Sprint 15"
            />
          </Field>
          <Field label="Goal" htmlFor="sprint-goal">
            <Textarea
              id="sprint-goal"
              rows={2}
              value={form.goal}
              onChange={(event) => setForm((f) => ({ ...f, goal: event.target.value }))}
              placeholder="What should be true when this sprint ends?"
            />
          </Field>
          <div className="grid gap-3 sm:grid-cols-2">
            <Field label="Start date" required htmlFor="sprint-start">
              <Input
                id="sprint-start"
                type="date"
                value={form.start_date}
                onChange={(event) => setForm((f) => ({ ...f, start_date: event.target.value }))}
              />
            </Field>
            <Field label="End date" required htmlFor="sprint-end">
              <Input
                id="sprint-end"
                type="date"
                value={form.end_date}
                onChange={(event) => setForm((f) => ({ ...f, end_date: event.target.value }))}
              />
            </Field>
          </div>
          <Field label="Capacity (hours)" hint="Optional team budget for the sprint" htmlFor="sprint-capacity">
            <Input
              id="sprint-capacity"
              type="number"
              min={0}
              value={form.capacity_hours}
              onChange={(event) => setForm((f) => ({ ...f, capacity_hours: event.target.value }))}
            />
          </Field>
        </div>
      </Modal>

      <ConfirmDialog
        open={Boolean(completing)}
        title={`Complete “${completing?.name ?? ''}”?`}
        description="Finished tasks are recorded in velocity. Unfinished tasks are returned to the backlog — they are never marked complete automatically."
        confirmLabel="Complete sprint"
        onConfirm={() => void completeSprint()}
        onCancel={() => setCompleting(null)}
        loading={busyId === completing?.id}
      />

      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete “${deleting?.name ?? ''}”?`}
        description="The sprint is removed and its tasks return to the backlog. This cannot be undone."
        confirmLabel="Delete sprint"
        onConfirm={() => void removeSprint()}
        onCancel={() => setDeleting(null)}
        loading={busyId === deleting?.id}
      />
    </div>
  );
}

export type { Backlog, Sprint, Velocity };
