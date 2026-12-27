import { useCallback, useEffect, useState } from 'react';
import { CalendarDays, GitBranch, Link2, MessageSquare, OctagonAlert, Timer, Trash2, Users } from 'lucide-react';
import { Avatar, Badge, Button, Field, Modal, ProgressBar, Select, Tabs, Textarea } from '@/components/ui';
import { PriorityPill, StatusPill } from '@/components/common';
import { TASK_STATUSES } from '@/utils/constants';
import { formatDate, formatDateTime, timeAgo } from '@/utils/format';
import { canEditTask, canPlanTasks } from '@/utils/permissions';
import { useAuth } from '@/context/AuthContext';
import { useToast } from '@/context/ToastContext';
import { ApiError } from '@/services/api';
import { blockersApi, githubApi, tasksApi } from '@/services';
import type { Blocker, Dependency, Task, TaskComment, TaskGitHubDetail, TaskGraph } from '@/types';

type Tab = 'details' | 'comments' | 'dependencies' | 'code';

interface Props {
  task: Task | null;
  onClose: () => void;
  onChanged: () => void;
  onEdit: (task: Task) => void;
  onDelete: (task: Task) => void;
}

export function TaskDetailPanel({ task, onClose, onChanged, onEdit, onDelete }: Props) {
  const { user } = useAuth();
  const toast = useToast();
  const [tab, setTab] = useState<Tab>('details');
  const [comments, setComments] = useState<TaskComment[]>([]);
  const [graph, setGraph] = useState<TaskGraph | null>(null);
  const [blockers, setBlockers] = useState<Blocker[]>([]);
  const [comment, setComment] = useState('');
  const [busy, setBusy] = useState(false);
  const [siblings, setSiblings] = useState<Task[]>([]);
  const [prerequisiteId, setPrerequisiteId] = useState('');
  const [code, setCode] = useState<TaskGitHubDetail | null>(null);

  const editable = canEditTask(user, task);
  const canPlan = canPlanTasks(user);
  const canUpdate = Boolean(user && task && (editable || task.assignee?.id === user.id));

  const load = useCallback(async () => {
    if (!task) return;
    try {
      const [commentRows, dependencyGraph, blockerPage, siblingPage, githubDetail] = await Promise.all([
        tasksApi.comments(task.id),
        tasksApi.dependencies(task.id),
        blockersApi.list({ task_id: task.id }),
        tasksApi.list({ project_id: task.project_id, page_size: 200 }),
        // a failing GitHub lookup must never block the rest of the panel
        githubApi.taskLinks(task.id).catch(() => null),
      ]);
      setComments(commentRows);
      setGraph(dependencyGraph);
      setBlockers(blockerPage.items);
      setSiblings(siblingPage.items.filter((item) => item.id !== task.id));
      setCode(githubDetail);
    } catch (error) {
      toast.error('Could not load task details', (error as ApiError).message);
    }
  }, [task, toast]);

  useEffect(() => {
    setTab('details');
    setComment('');
    setPrerequisiteId('');
    void load();
  }, [task?.id, load]);

  if (!task) return null;

  const changeStatus = async (status: string) => {
    setBusy(true);
    try {
      await tasksApi.updateStatus(task.id, status);
      toast.success('Task updated', `Moved to ${status.replace('_', ' ').toLowerCase()}`);
      onChanged();
      await load();
    } catch (error) {
      toast.error('Could not update status', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const changeProgress = async (progress: number) => {
    setBusy(true);
    try {
      await tasksApi.updateProgress(task.id, progress);
      onChanged();
      await load();
    } catch (error) {
      toast.error('Could not update progress', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const addComment = async () => {
    if (!comment.trim()) return;
    setBusy(true);
    try {
      await tasksApi.addComment(task.id, comment.trim());
      setComment('');
      toast.success('Comment added');
      await load();
      onChanged();
    } catch (error) {
      toast.error('Could not add comment', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const addDependency = async () => {
    if (!prerequisiteId) return;
    setBusy(true);
    try {
      await tasksApi.addDependency(task.id, prerequisiteId);
      setPrerequisiteId('');
      toast.success('Dependency added');
      await load();
      onChanged();
    } catch (error) {
      const err = error as ApiError;
      toast.error(err.code === 'dependency_cycle' ? 'Circular dependency blocked' : 'Could not add dependency', err.message);
    } finally {
      setBusy(false);
    }
  };

  const linkSuggestion = async (linkType: string, externalId: string) => {
    if (!task || !code) return;
    const suggestion = code.suggestions.find(
      (item) => item.link_type === linkType && item.external_id === externalId,
    );
    if (!suggestion?.repository_id) {
      toast.error('Cannot link', 'The repository for this suggestion is no longer tracked');
      return;
    }
    setBusy(true);
    try {
      await githubApi.createLink({
        task_id: task.id,
        repository_id: suggestion.repository_id,
        link_type: linkType,
        // PR identifiers are sent as the plain number, commits as the sha
        identifier: suggestion.number ? String(suggestion.number) : suggestion.external_id,
      });
      toast.success('Linked to task', suggestion.title);
      await load();
      onChanged();
    } catch (error) {
      toast.error('Could not link', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const unlinkCode = async (linkId: string) => {
    setBusy(true);
    try {
      await githubApi.deleteLink(linkId);
      toast.success('Link removed');
      await load();
      onChanged();
    } catch (error) {
      toast.error('Could not remove link', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  const removeDependency = async (dependency: Dependency) => {
    setBusy(true);
    try {
      await tasksApi.removeDependency(dependency.id, task.id);
      toast.success('Dependency removed');
      await load();
      onChanged();
    } catch (error) {
      toast.error('Could not remove dependency', (error as ApiError).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      open={Boolean(task)}
      onClose={onClose}
      size="xl"
      title={task.title}
      description={`${task.project_key} · ${task.project_name}`}
      footer={
        <>
          {editable ? (
            <Button variant="secondary" onClick={() => onEdit(task)} size="sm">
              Edit task
            </Button>
          ) : null}
          {canPlan ? (
            <Button
              variant="ghost"
              size="sm"
              className="text-rose-600 hover:bg-rose-50 dark:text-rose-400 dark:hover:bg-rose-950/40"
              icon={<Trash2 className="h-4 w-4" />}
              onClick={() => onDelete(task)}
            >
              Delete
            </Button>
          ) : null}
          <Button variant="secondary" onClick={onClose} size="sm">
            Close
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <StatusPill status={task.status} />
          <PriorityPill priority={task.priority} />
          {task.is_overdue ? <Badge tone="danger">Overdue</Badge> : null}
          {task.team_name ? <Badge tone="neutral">{task.team_name}</Badge> : null}
          {graph?.is_blocked ? <Badge tone="warning">Blocked by dependency</Badge> : null}
          {task.open_blockers > 0 ? (
            <Badge tone="danger">
              <OctagonAlert className="h-3 w-3" /> {task.open_blockers} open blocker(s)
            </Badge>
          ) : null}
        </div>

        <div className="grid gap-3 rounded-xl border border-slate-200 bg-slate-50 p-3 sm:grid-cols-2 lg:grid-cols-4 dark:border-slate-800 dark:bg-slate-900">
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Assignee</p>
            <div className="mt-1 flex items-center gap-2">
              {task.assignee ? (
                <>
                  <Avatar name={task.assignee.full_name} color={task.assignee.avatar_color} size="xs" />
                  <span className="truncate text-sm text-slate-800 dark:text-slate-200">{task.assignee.full_name}</span>
                </>
              ) : (
                <span className="text-sm text-slate-400">Unassigned</span>
              )}
            </div>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Schedule</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-800 dark:text-slate-200">
              <CalendarDays className="h-3.5 w-3.5 text-slate-400" />
              {formatDate(task.start_date)} → {formatDate(task.due_date)}
            </p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Effort</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-800 dark:text-slate-200">
              <Timer className="h-3.5 w-3.5 text-slate-400" />
              {task.estimated_hours ?? '—'}h est · weight {task.weight}
            </p>
          </div>
          <div>
            <p className="text-[11px] uppercase tracking-wide text-slate-500 dark:text-slate-400">Created</p>
            <p className="mt-1 flex items-center gap-1.5 text-sm text-slate-800 dark:text-slate-200">
              <Users className="h-3.5 w-3.5 text-slate-400" />
              {task.created_by.full_name} · {timeAgo(task.created_at)}
            </p>
          </div>
        </div>

        <Tabs<Tab>
          tabs={[
            { value: 'details', label: 'Details' },
            { value: 'comments', label: 'Comments', count: comments.length },
            { value: 'dependencies', label: 'Dependencies', count: (graph?.prerequisites.length ?? 0) + (graph?.dependents.length ?? 0) },
            { value: 'code', label: 'Code', count: code?.links.length ?? 0 },
          ]}
          active={tab}
          onChange={setTab}
        />

        {tab === 'details' ? (
          <div className="space-y-4">
            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Description</p>
              <p className="mt-1 whitespace-pre-line text-sm text-slate-700 dark:text-slate-300">
                {task.description || 'No description provided.'}
              </p>
            </div>

            <div>
              <div className="flex items-center justify-between">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Progress</p>
                <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">{task.progress}%</span>
              </div>
              <ProgressBar value={task.progress} className="mt-1.5" tone={task.progress >= 100 ? 'success' : 'brand'} />
              {canUpdate ? (
                <div className="mt-2 flex flex-wrap items-center gap-2">
                  <input
                    type="range"
                    min={0}
                    max={100}
                    step={5}
                    value={task.progress}
                    onChange={(event) => void changeProgress(Number(event.target.value))}
                    className="h-1.5 w-40 cursor-pointer accent-brand-600"
                    aria-label="Update progress"
                    disabled={busy}
                  />
                  <Select
                    value={task.status}
                    onChange={(event) => void changeStatus(event.target.value)}
                    className="h-8 w-40 text-xs"
                    aria-label="Update status"
                    disabled={busy}
                  >
                    {TASK_STATUSES.map((status) => (
                      <option key={status.value} value={status.value}>
                        {status.label}
                      </option>
                    ))}
                  </Select>
                </div>
              ) : null}
            </div>

            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">Blockers</p>
              {blockers.length === 0 ? (
                <p className="mt-1 text-xs text-slate-400">No blockers linked to this task.</p>
              ) : (
                <ul className="mt-1.5 space-y-1.5">
                  {blockers.map((blocker) => (
                    <li key={blocker.id} className="flex items-center justify-between rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
                      <span className="truncate font-medium text-slate-700 dark:text-slate-200">{blocker.title}</span>
                      <Badge tone={blocker.status === 'RESOLVED' ? 'success' : 'danger'}>{blocker.status}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        ) : null}

        {tab === 'comments' ? (
          <div className="space-y-3">
            <div className="space-y-2">
              {comments.length === 0 ? (
                <p className="text-xs text-slate-400">No comments yet.</p>
              ) : (
                comments.map((item) => (
                  <div key={item.id} className="flex gap-2.5 rounded-lg border border-slate-200 p-3 dark:border-slate-800">
                    <Avatar name={item.author.full_name} color={item.author.avatar_color} size="sm" />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <p className="truncate text-xs font-semibold text-slate-800 dark:text-slate-200">{item.author.full_name}</p>
                        <span className="shrink-0 text-[10px] text-slate-400">{formatDateTime(item.created_at)}</span>
                      </div>
                      <p className="mt-1 whitespace-pre-line text-xs text-slate-600 dark:text-slate-300">{item.body}</p>
                    </div>
                  </div>
                ))
              )}
            </div>
            <Field label="Add a comment" htmlFor="task-comment">
              <Textarea
                id="task-comment"
                rows={3}
                value={comment}
                onChange={(event) => setComment(event.target.value)}
                placeholder="Share progress, blockers or review notes…"
              />
            </Field>
            <Button size="sm" onClick={() => void addComment()} loading={busy} disabled={!comment.trim()} icon={<MessageSquare className="h-4 w-4" />}>
              Post comment
            </Button>
          </div>
        ) : null}

        {tab === 'code' ? (
          <div className="space-y-4">
            <div className="rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800">
              <span className="text-slate-500 dark:text-slate-400">Reference to use in commits / PR titles: </span>
              <code className="rounded bg-slate-100 px-1 py-0.5 font-medium text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                {code?.task_reference ?? '—'}
              </code>
            </div>

            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Linked commits &amp; pull requests ({code?.links.length ?? 0})
              </p>
              {code?.links.length ? (
                <ul className="mt-1.5 space-y-2">
                  {code.links.map((link) => (
                    <li
                      key={link.id}
                      className="rounded-lg border border-slate-200 px-3 py-2 text-xs dark:border-slate-800"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <a
                          href={link.url}
                          target="_blank"
                          rel="noreferrer"
                          className="min-w-0 flex-1 truncate font-medium text-slate-700 hover:text-brand-600 dark:text-slate-200"
                        >
                          {link.link_type === 'PULL_REQUEST' && link.number ? `#${link.number} ` : ''}
                          {link.title}
                        </a>
                        {canPlan ? (
                          <button
                            type="button"
                            onClick={() => void unlinkCode(link.id)}
                            className="text-slate-400 transition hover:text-rose-600"
                            aria-label="Unlink"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        ) : null}
                      </div>
                      <div className="mt-1 flex flex-wrap items-center gap-1 text-[11px] text-slate-500 dark:text-slate-400">
                        <Badge tone={link.link_type === 'PULL_REQUEST' ? 'brand' : 'neutral'}>
                          {link.link_type === 'PULL_REQUEST' ? 'PR' : 'commit'}
                        </Badge>
                        {link.state ? (
                          <Badge tone={link.state === 'merged' || link.state === 'closed' ? 'success' : 'neutral'}>
                            {link.state}
                          </Badge>
                        ) : null}
                        {link.review_state ? (
                          <Badge tone={link.review_state === 'approved' ? 'success' : link.review_state === 'changes_requested' ? 'danger' : 'warning'}>
                            {link.review_state.replace('_', ' ')}
                          </Badge>
                        ) : null}
                        {link.checks_state ? (
                          <Badge tone={link.checks_state === 'success' ? 'success' : link.checks_state === 'failure' ? 'danger' : 'warning'}>
                            ci {link.checks_state}
                          </Badge>
                        ) : null}
                        <span>{link.author_login ?? 'unknown'}</span>
                        <span>·</span>
                        <span>{timeAgo(link.committed_at ?? link.created_at)}</span>
                      </div>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-2 text-xs text-slate-500 dark:text-slate-400">
                  Nothing linked yet. Mention the reference above in a commit message and sync the repository.
                </p>
              )}
            </div>

            {code?.suggestions.length ? (
              <div>
                <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Suggested links ({code.suggestions.length})
                </p>
                <ul className="mt-1.5 space-y-1.5">
                  {code.suggestions.map((suggestion) => (
                    <li
                      key={`${suggestion.link_type}-${suggestion.external_id}`}
                      className="flex items-start justify-between gap-2 rounded-lg border border-dashed border-slate-300 px-3 py-2 text-xs dark:border-slate-700"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-medium text-slate-700 dark:text-slate-200">{suggestion.title}</p>
                        <p className="text-[11px] text-slate-500 dark:text-slate-400">{suggestion.reason}</p>
                      </div>
                      {canPlan && code ? (
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => void linkSuggestion(suggestion.link_type, suggestion.external_id)}
                          loading={busy}
                        >
                          <Link2 className="h-3.5 w-3.5" /> Link
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}

        {tab === 'dependencies' ? (
          <div className="space-y-4">
            {graph?.is_blocked ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300">
                {graph.blocked_reason}
              </div>
            ) : null}

            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Prerequisites ({graph?.prerequisites.length ?? 0})
              </p>
              {graph?.prerequisites.length ? (
                <ul className="mt-1.5 space-y-1.5">
                  {graph.prerequisites.map((dependency) => (
                    <li key={dependency.id} className="flex items-center justify-between gap-2 rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                      <div className="min-w-0">
                        <p className="truncate text-xs font-medium text-slate-800 dark:text-slate-200">{dependency.depends_on_title}</p>
                        <p className="text-[10px] text-slate-500 dark:text-slate-400">
                          {dependency.depends_on_status.replace('_', ' ')} · due {formatDate(dependency.depends_on_due_date)}
                          {dependency.is_prerequisite_delayed ? ' · delayed' : ''}
                        </p>
                      </div>
                      {editable ? (
                        <Button variant="ghost" size="sm" onClick={() => void removeDependency(dependency)} disabled={busy}>
                          Remove
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-xs text-slate-400">No prerequisites.</p>
              )}
            </div>

            <div>
              <p className="text-xs font-medium uppercase tracking-wide text-slate-500 dark:text-slate-400">
                Dependents ({graph?.dependents.length ?? 0})
              </p>
              {graph?.dependents.length ? (
                <ul className="mt-1.5 space-y-1.5">
                  {graph.dependents.map((dependency) => (
                    <li key={dependency.id} className="rounded-lg border border-slate-200 px-3 py-2 dark:border-slate-800">
                      <p className="truncate text-xs font-medium text-slate-800 dark:text-slate-200">{dependency.task_title}</p>
                      <p className="text-[10px] text-slate-500 dark:text-slate-400">
                        Waiting on this task · {dependency.depends_on_status.replace('_', ' ')}
                      </p>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-xs text-slate-400">No tasks depend on this one.</p>
              )}
            </div>

            {editable ? (
              <div className="flex flex-wrap items-end gap-2 rounded-lg border border-dashed border-slate-300 p-3 dark:border-slate-700">
                <div className="min-w-[14rem] flex-1">
                  <Field label="Add prerequisite" htmlFor="dependency-select" hint="Circular dependencies are rejected by the server">
                    <Select id="dependency-select" value={prerequisiteId} onChange={(event) => setPrerequisiteId(event.target.value)}>
                      <option value="">Select a task…</option>
                      {siblings.map((item) => (
                        <option key={item.id} value={item.id}>
                          {item.title}
                        </option>
                      ))}
                    </Select>
                  </Field>
                </div>
                <Button size="sm" onClick={() => void addDependency()} loading={busy} disabled={!prerequisiteId} icon={<Link2 className="h-4 w-4" />}>
                  Add dependency
                </Button>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </Modal>
  );
}
