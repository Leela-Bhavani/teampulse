import { useCallback, useMemo, useState } from 'react';
import { LayoutGrid, List, Plus, Search } from 'lucide-react';
import {
  Button,
  Card,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Select,
  Tabs,
} from '@/components/ui';
import { PageHeader } from '@/components/common';
import { KanbanBoard } from '@/components/tasks/KanbanBoard';
import { TaskTable } from '@/components/tasks/TaskTable';
import { TaskFormModal } from '@/components/tasks/TaskFormModal';
import { TaskDetailPanel } from '@/components/tasks/TaskDetailPanel';
import { PRIORITIES, TASK_STATUSES } from '@/utils/constants';
import { titleCase } from '@/utils/format';
import { canPlanTasks } from '@/utils/permissions';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { useRealtimeRefresh } from '@/context/RealtimeContext';
import { projectsApi, tasksApi } from '@/services';
import { ApiError } from '@/services/api';
import type { Task, TaskStatus } from '@/types';

type View = 'board' | 'list';

export default function TasksPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [view, setView] = useState<View>('board');
  const [projectId, setProjectId] = useState('');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [assignee, setAssignee] = useState('');
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [sort, setSort] = useState('due_date:asc');
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Task | null>(null);
  const [selected, setSelected] = useState<Task | null>(null);
  const [deleting, setDeleting] = useState<Task | null>(null);
  const [busy, setBusy] = useState(false);

  const projects = useQuery((signal) => projectsApi.list({ page_size: 100 }), []);
  const activeProjectId = projectId || projects.data?.items[0]?.id || '';

  const listParams = useMemo(() => {
    const [sort_by, sort_dir] = sort.split(':');
    return {
      project_id: activeProjectId || undefined,
      q: search || undefined,
      status: status || undefined,
      priority: priority || undefined,
      assignee_id: assignee || undefined,
      overdue_only: overdueOnly || undefined,
      sort_by,
      sort_dir,
      page,
      page_size: 25,
    };
  }, [activeProjectId, search, status, priority, assignee, overdueOnly, sort, page]);

  const board = useQuery((signal) => tasksApi.board(activeProjectId), [activeProjectId], { skip: !activeProjectId || view !== 'board' });
  const list = useQuery((signal) => tasksApi.list(listParams), [JSON.stringify(listParams)], { skip: view !== 'list' });

  const refresh = useCallback(() => {
    void board.refetch();
    void list.refetch();
  }, [board, list]);

  useRealtimeRefresh(['task:'], refresh);

  const moveTask = async (task: Task, nextStatus: TaskStatus, position: number) => {
    try {
      await tasksApi.move(task.id, nextStatus, position);
      toast.success('Task moved', `${task.title} → ${nextStatus.replace('_', ' ').toLowerCase()}`);
      await board.refetch();
    } catch (error) {
      toast.error('Could not move task', (error as ApiError).message);
    }
  };

  const saveTask = async (payload: Record<string, unknown>) => {
    if (editing) {
      await tasksApi.update(editing.id, payload);
      toast.success('Task updated');
    } else {
      await tasksApi.create(payload);
      toast.success('Task created');
    }
    refresh();
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    try {
      await tasksApi.remove(deleting.id);
      toast.success('Task deleted');
      setDeleting(null);
      setSelected(null);
      refresh();
    } catch (error) {
      toast.error('Could not delete task', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const total = list.data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / (list.data?.page_size ?? 25)));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Tasks"
        description="Kanban and list views over the same PostgreSQL data — drag a card to change its status."
        actions={
          canPlanTasks(user) ? (
            <Button icon={<Plus className="h-4 w-4" />} onClick={() => { setEditing(null); setFormOpen(true); }}>
              New task
            </Button>
          ) : null
        }
      />

      <Card className="p-3">
        <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
          <div className="flex items-center gap-2">
            <Select
              value={activeProjectId}
              onChange={(event) => {
                setProjectId(event.target.value);
                setPage(1);
              }}
              aria-label="Select project"
              className="w-full lg:w-64"
            >
              {(projects.data?.items ?? []).map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
            <div className="flex rounded-lg border border-slate-200 p-0.5 dark:border-slate-700">
              <button
                type="button"
                onClick={() => setView('board')}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                  view === 'board' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
                aria-pressed={view === 'board'}
              >
                <LayoutGrid className="h-3.5 w-3.5" /> Board
              </button>
              <button
                type="button"
                onClick={() => setView('list')}
                className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1.5 text-xs font-medium transition ${
                  view === 'list' ? 'bg-brand-600 text-white' : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
                aria-pressed={view === 'list'}
              >
                <List className="h-3.5 w-3.5" /> List
              </button>
            </div>
          </div>

          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              className="pl-9"
              placeholder="Search tasks…"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              aria-label="Search tasks"
            />
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Select value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }} aria-label="Filter by status" className="w-36">
              <option value="">All statuses</option>
              {TASK_STATUSES.map((item) => (
                <option key={item.value} value={item.value}>
                  {item.label}
                </option>
              ))}
            </Select>
            <Select value={priority} onChange={(event) => { setPriority(event.target.value); setPage(1); }} aria-label="Filter by priority" className="w-32">
              <option value="">Any priority</option>
              {PRIORITIES.map((item) => (
                <option key={item} value={item}>
                  {titleCase(item)}
                </option>
              ))}
            </Select>
            <Select value={sort} onChange={(event) => setSort(event.target.value)} aria-label="Sort tasks" className="w-40">
              <option value="due_date:asc">Due date ↑</option>
              <option value="due_date:desc">Due date ↓</option>
              <option value="priority:desc">Priority</option>
              <option value="created_at:desc">Newest</option>
              <option value="progress:desc">Progress</option>
            </Select>
            <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 dark:text-slate-300">
              <input
                type="checkbox"
                checked={overdueOnly}
                onChange={(event) => {
                  setOverdueOnly(event.target.checked);
                  setPage(1);
                }}
                className="h-3.5 w-3.5 rounded border-slate-300 text-brand-600"
              />
              Overdue only
            </label>
          </div>
        </div>
      </Card>

      {view === 'board' ? (
        !activeProjectId ? (
          <Card>
            <EmptyState title="No projects available" description="Create a project before adding tasks." />
          </Card>
        ) : board.loading && !board.data ? (
          <LoadingState label="Loading board…" rows={4} />
        ) : board.error ? (
          <ErrorState message={board.error.message} onRetry={() => void board.refetch()} />
        ) : (
          <KanbanBoard board={board.data} onOpenTask={setSelected} onMove={moveTask} canDrag={Boolean(user)} />
        )
      ) : (
        <Card>
          {list.loading && !list.data ? (
            <LoadingState label="Loading tasks…" rows={5} />
          ) : list.error ? (
            <ErrorState message={list.error.message} onRetry={() => void list.refetch()} />
          ) : !list.data?.items.length ? (
            <EmptyState
              icon={<List className="h-5 w-5" />}
              title="No tasks match these filters"
              description="Adjust the search, status or priority filters."
              action={canPlanTasks(user) ? <Button size="sm" onClick={() => setFormOpen(true)}>New task</Button> : undefined}
            />
          ) : (
            <>
              <TaskTable tasks={list.data.items} onOpenTask={setSelected} />
              <div className="flex items-center justify-between border-t border-slate-100 px-5 py-3 text-xs text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <span>
                  Page {list.data.page} of {pages} · {total} tasks
                </span>
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage((current) => Math.max(1, current - 1))}>
                    Previous
                  </Button>
                  <Button variant="secondary" size="sm" disabled={page >= pages} onClick={() => setPage((current) => current + 1)}>
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </Card>
      )}

      <TaskFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        onSubmit={saveTask}
        projects={projects.data?.items ?? []}
        defaultProjectId={activeProjectId}
        task={editing}
      />

      <TaskDetailPanel
        task={selected}
        onClose={() => setSelected(null)}
        onChanged={refresh}
        onEdit={(task) => {
          setEditing(task);
          setSelected(null);
          setFormOpen(true);
        }}
        onDelete={(task) => setDeleting(task)}
      />

      <ConfirmDialog
        open={Boolean(deleting)}
        title="Delete task?"
        description={`"${deleting?.title ?? ''}" will be permanently removed and project progress recalculated.`}
        confirmLabel="Delete task"
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
        loading={busy}
      />
    </div>
  );
}
