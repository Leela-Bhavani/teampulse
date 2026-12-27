import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { FolderKanban, Plus, Search, SlidersHorizontal, Trash2 } from 'lucide-react';
import { Badge, Button, Card, ConfirmDialog, EmptyState, ErrorState, Input, LoadingState, Select } from '@/components/ui';
import { HealthPill, PageHeader, PriorityPill, ProgressCell, ProjectStatusPill } from '@/components/common';
import { ProjectFormModal } from '@/components/projects/ProjectFormModal';
import { PRIORITIES, PROJECT_STATUSES, PROJECT_STATUS_LABEL } from '@/utils/constants';
import { formatDate, titleCase } from '@/utils/format';
import { canCreateProject, canManageProject } from '@/utils/permissions';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { useQuery } from '@/hooks/useQuery';
import { projectsApi } from '@/services';
import { ApiError } from '@/services/api';
import type { ProjectSummary } from '@/types';

export default function ProjectsPage() {
  const { user } = useAuth();
  const toast = useToast();
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [priority, setPriority] = useState('');
  const [sortBy, setSortBy] = useState('created_at');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<ProjectSummary | null>(null);
  const [deleting, setDeleting] = useState<ProjectSummary | null>(null);
  const [busy, setBusy] = useState(false);

  const params = useMemo(
    () => ({
      q: search || undefined,
      status: status || undefined,
      priority: priority || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      page,
      page_size: 12,
    }),
    [search, status, priority, sortBy, sortDir, page],
  );

  const { data, loading, error, refetch } = useQuery((signal) => projectsApi.list(params), [JSON.stringify(params)]);

  const save = async (payload: Record<string, unknown>) => {
    if (editing) {
      await projectsApi.update(editing.id, payload);
      toast.success('Project updated', String(payload.name ?? ''));
    } else {
      await projectsApi.create(payload);
      toast.success('Project created', String(payload.name ?? ''));
    }
    await refetch();
  };

  const confirmDelete = async () => {
    if (!deleting) return;
    setBusy(true);
    try {
      await projectsApi.remove(deleting.id);
      toast.success('Project deleted', `${deleting.key} and its tasks were removed`);
      setDeleting(null);
      await refetch();
    } catch (err) {
      toast.error('Could not delete project', (err as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const total = data?.total ?? 0;
  const pageSize = data?.page_size ?? 12;
  const pages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <div className="space-y-4">
      <PageHeader
        title="Projects"
        description="Every project aggregates its teams, tasks, blockers and rule-based health into one view."
        actions={
          canCreateProject(user) ? (
            <Button
              icon={<Plus className="h-4 w-4" />}
              onClick={() => {
                setEditing(null);
                setFormOpen(true);
              }}
            >
              New project
            </Button>
          ) : null
        }
      />

      <Card className="p-3">
        <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
            <Input
              className="pl-9"
              placeholder="Search by name, key or description…"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value);
                setPage(1);
              }}
              aria-label="Search projects"
            />
          </div>
          <div className="flex items-center gap-2">
            <Select
              value={status}
              onChange={(event) => {
                setStatus(event.target.value);
                setPage(1);
              }}
              aria-label="Filter by status"
              className="w-full sm:w-40"
            >
              <option value="">All statuses</option>
              {PROJECT_STATUSES.map((item) => (
                <option key={item} value={item}>
                  {PROJECT_STATUS_LABEL[item]}
                </option>
              ))}
            </Select>
            <Select
              value={priority}
              onChange={(event) => {
                setPriority(event.target.value);
                setPage(1);
              }}
              aria-label="Filter by priority"
              className="w-full sm:w-36"
            >
              <option value="">All priorities</option>
              {PRIORITIES.map((item) => (
                <option key={item} value={item}>
                  {titleCase(item)}
                </option>
              ))}
            </Select>
            <Select
              value={`${sortBy}:${sortDir}`}
              onChange={(event) => {
                const [nextSort, nextDir] = event.target.value.split(':');
                setSortBy(nextSort);
                setSortDir(nextDir);
              }}
              aria-label="Sort projects"
              className="w-full sm:w-44"
            >
              <option value="created_at:desc">Newest first</option>
              <option value="deadline:asc">Deadline (soonest)</option>
              <option value="name:asc">Name (A→Z)</option>
              <option value="priority:desc">Priority</option>
            </Select>
          </div>
        </div>
      </Card>

      {loading && !data ? (
        <LoadingState label="Loading projects…" rows={4} />
      ) : error ? (
        <ErrorState message={error.message} onRetry={() => void refetch()} />
      ) : data && data.items.length === 0 ? (
        <Card>
          <EmptyState
            icon={<FolderKanban className="h-5 w-5" />}
            title="No projects found"
            description={search || status || priority ? 'Try adjusting your filters.' : 'Create your first project to start tracking delivery.'}
            action={
              canCreateProject(user) ? (
                <Button size="sm" icon={<Plus className="h-4 w-4" />} onClick={() => setFormOpen(true)}>
                  New project
                </Button>
              ) : undefined
            }
          />
        </Card>
      ) : (
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {data?.items.map((project) => (
            <Card key={project.id} className="flex flex-col p-4 transition hover:shadow-pop">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <Badge tone="brand">{project.key}</Badge>
                    <ProjectStatusPill status={project.status} />
                  </div>
                  <Link
                    to={`/projects/${project.id}`}
                    className="mt-2 block truncate text-sm font-semibold text-slate-900 hover:text-brand-600 dark:text-slate-100 dark:hover:text-brand-300"
                  >
                    {project.name}
                  </Link>
                  <p className="mt-0.5 line-clamp-2 text-xs text-slate-500 dark:text-slate-400">
                    {project.description || 'No description'}
                  </p>
                </div>
                <HealthPill status={project.health_status} />
              </div>

              <div className="mt-3">
                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-slate-400">
                  <span>Progress</span>
                  <span className="font-semibold text-slate-700 dark:text-slate-200">{project.progress}%</span>
                </div>
                <ProgressCell value={project.progress} />
              </div>

              <dl className="mt-3 grid grid-cols-2 gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                <div className="flex items-center justify-between rounded-lg bg-slate-50 px-2 py-1.5 dark:bg-slate-800/60">
                  <dt>Tasks</dt>
                  <dd className="font-semibold text-slate-700 dark:text-slate-200">
                    {project.completed_tasks}/{project.task_count}
                  </dd>
                </div>
                <div className="flex items-center justify-between rounded-lg bg-slate-50 px-2 py-1.5 dark:bg-slate-800/60">
                  <dt>Teams</dt>
                  <dd className="font-semibold text-slate-700 dark:text-slate-200">{project.team_count}</dd>
                </div>
                <div className="flex items-center justify-between rounded-lg bg-slate-50 px-2 py-1.5 dark:bg-slate-800/60">
                  <dt>Overdue</dt>
                  <dd className={`font-semibold ${project.overdue_tasks ? 'text-rose-600 dark:text-rose-400' : 'text-slate-700 dark:text-slate-200'}`}>
                    {project.overdue_tasks}
                  </dd>
                </div>
                <div className="flex items-center justify-between rounded-lg bg-slate-50 px-2 py-1.5 dark:bg-slate-800/60">
                  <dt>Blockers</dt>
                  <dd className={`font-semibold ${project.open_blockers ? 'text-rose-600 dark:text-rose-400' : 'text-slate-700 dark:text-slate-200'}`}>
                    {project.open_blockers}
                  </dd>
                </div>
              </dl>

              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3 text-[11px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <span className="truncate">
                  {project.manager.full_name} · due {formatDate(project.deadline)}
                </span>
                <span className={project.days_remaining < 0 ? 'font-semibold text-rose-600 dark:text-rose-400' : ''}>
                  {project.days_remaining < 0 ? `${Math.abs(project.days_remaining)}d late` : `${project.days_remaining}d left`}
                </span>
              </div>

              <div className="mt-3 flex items-center gap-2">
                <Link
                  to={`/projects/${project.id}`}
                  className="flex-1 rounded-lg bg-slate-100 px-3 py-1.5 text-center text-xs font-medium text-slate-700 transition hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
                >
                  Open project
                </Link>
                {canManageProject(user, project) ? (
                  <>
                    <Button
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setEditing(project);
                        setFormOpen(true);
                      }}
                    >
                      Edit
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
                      onClick={() => setDeleting(project)}
                      aria-label={`Delete ${project.name}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </Button>
                  </>
                ) : null}
              </div>
              <div className="mt-2 flex items-center gap-1.5">
                <PriorityPill priority={project.priority} />
                {project.health_status !== 'ON_TRACK' ? (
                  <span className="text-[10px] text-slate-400">
                    <SlidersHorizontal className="mr-0.5 inline h-3 w-3" />
                    {project.overdue_tasks} overdue · {project.open_blockers} blockers
                  </span>
                ) : null}
              </div>
            </Card>
          ))}
        </div>
      )}

      {pages > 1 ? (
        <div className="flex items-center justify-between text-xs text-slate-500 dark:text-slate-400">
          <span>
            Page {data?.page ?? 1} of {pages} · {total} projects
          </span>
          <div className="flex gap-2">
            <Button variant="secondary" size="sm" disabled={(data?.page ?? 1) <= 1} onClick={() => setPage((p) => Math.max(1, p - 1))}>
              Previous
            </Button>
            <Button variant="secondary" size="sm" disabled={(data?.page ?? 1) >= pages} onClick={() => setPage((p) => p + 1)}>
              Next
            </Button>
          </div>
        </div>
      ) : null}

      <ProjectFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        onSubmit={save}
        project={editing}
        canAssignManager={user?.role === 'ADMIN'}
      />

      <ConfirmDialog
        open={Boolean(deleting)}
        title={`Delete ${deleting?.key ?? 'project'}?`}
        description="Teams, tasks, dependencies, blockers and milestones for this project will be permanently removed."
        confirmLabel="Delete project"
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleting(null)}
        loading={busy}
      />
    </div>
  );
}
