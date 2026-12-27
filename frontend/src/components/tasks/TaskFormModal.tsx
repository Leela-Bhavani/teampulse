import { useEffect, useMemo, useState } from 'react';
import { Button, Field, Input, Modal, Select, Textarea } from '@/components/ui';
import { PRIORITIES, TASK_STATUSES } from '@/utils/constants';
import { titleCase } from '@/utils/format';
import type { ProjectSummary, Task, TeamSummary, User } from '@/types';
import { teamsApi, usersApi } from '@/services';

export interface TaskFormValues {
  title: string;
  description: string;
  project_id: string;
  team_id: string;
  assignee_id: string;
  priority: string;
  status: string;
  start_date: string;
  due_date: string;
  estimated_hours: string;
  weight: string;
}

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: Record<string, unknown>) => Promise<void>;
  projects: ProjectSummary[];
  defaultProjectId?: string;
  defaultTeamId?: string;
  task?: Task | null;
}

const today = () => new Date().toISOString().slice(0, 10);
const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

export function TaskFormModal({ open, onClose, onSubmit, projects, defaultProjectId, defaultTeamId, task }: Props) {
  const [values, setValues] = useState<TaskFormValues>({
    title: '',
    description: '',
    project_id: defaultProjectId ?? '',
    team_id: defaultTeamId ?? '',
    assignee_id: '',
    priority: 'MEDIUM',
    status: 'TODO',
    start_date: today(),
    due_date: inDays(7),
    estimated_hours: '',
    weight: '1',
  });
  const [teams, setTeams] = useState<TeamSummary[]>([]);
  const [members, setMembers] = useState<User[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setValues({
      title: task?.title ?? '',
      description: task?.description ?? '',
      project_id: task?.project_id ?? defaultProjectId ?? projects[0]?.id ?? '',
      team_id: task?.team_id ?? defaultTeamId ?? '',
      assignee_id: task?.assignee?.id ?? '',
      priority: task?.priority ?? 'MEDIUM',
      status: task?.status ?? 'TODO',
      start_date: task?.start_date ?? today(),
      due_date: task?.due_date ?? inDays(7),
      estimated_hours: task?.estimated_hours != null ? String(task.estimated_hours) : '',
      weight: task?.weight != null ? String(task.weight) : '1',
    });
  }, [open, task, defaultProjectId, defaultTeamId, projects]);

  useEffect(() => {
    if (!open || !values.project_id) return;
    let active = true;
    teamsApi
      .list({ project_id: values.project_id })
      .then((rows) => active && setTeams(rows))
      .catch(() => active && setTeams([]));
    usersApi
      .list({ page_size: 100 })
      .then((page) => active && setMembers(page.items))
      .catch(() => active && setMembers([]));
    return () => {
      active = false;
    };
  }, [open, values.project_id]);

  const selectedTeam = useMemo(() => teams.find((team) => team.id === values.team_id), [teams, values.team_id]);
  const project = useMemo(() => projects.find((item) => item.id === values.project_id), [projects, values.project_id]);

  const update =
    (key: keyof TaskFormValues) =>
    (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setValues((current) => ({ ...current, [key]: event.target.value }));

  const submit = async (event?: React.FormEvent) => {
    event?.preventDefault();
    setError(null);
    if (!values.title.trim()) return setError('A task title is required');
    if (!values.project_id) return setError('Select a project');
    if (values.due_date < values.start_date) return setError('Due date cannot be before the start date');
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        project_id: values.project_id,
        team_id: values.team_id || null,
        title: values.title.trim(),
        description: values.description || null,
        assignee_id: values.assignee_id || null,
        priority: values.priority,
        status: values.status,
        start_date: values.start_date,
        due_date: values.due_date,
        estimated_hours: values.estimated_hours === '' ? null : Number(values.estimated_hours),
        weight: values.weight === '' ? 1 : Number(values.weight),
      };
      if (task) delete payload.project_id;
      await onSubmit(payload);
      onClose();
    } catch (err) {
      setError((err as Error).message || 'Could not save the task');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={task ? 'Edit task' : 'Create task'}
      description={task ? `${task.project_key} · ${task.title}` : 'Tasks roll up automatically into team and project progress.'}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="button" onClick={() => void submit()} loading={saving}>
            {task ? 'Save changes' : 'Create task'}
          </Button>
        </>
      }
    >
      <form id="task-form" onSubmit={submit} className="space-y-3.5">
        <Field label="Title" required htmlFor="task-title">
          <Input id="task-title" value={values.title} onChange={update('title')} placeholder="Implement cart persistence API" />
        </Field>
        <Field label="Description" htmlFor="task-description">
          <Textarea id="task-description" value={values.description} onChange={update('description')} rows={3} placeholder="What needs to be built and why?" />
        </Field>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Project" required htmlFor="task-project">
            <Select id="task-project" value={values.project_id} onChange={update('project_id')} disabled={Boolean(task)}>
              <option value="">Select project…</option>
              {projects.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.key} · {item.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Team" htmlFor="task-team">
            <Select id="task-team" value={values.team_id} onChange={update('team_id')}>
              <option value="">Unassigned team</option>
              {teams.map((team) => (
                <option key={team.id} value={team.id}>
                  {team.name}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Assignee" htmlFor="task-assignee" hint={selectedTeam ? `Members of ${selectedTeam.name}` : 'Must belong to the selected team'}>
            <Select id="task-assignee" value={values.assignee_id} onChange={update('assignee_id')}>
              <option value="">Unassigned</option>
              {members.map((member) => (
                <option key={member.id} value={member.id}>
                  {member.full_name} · {titleCase(member.role)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Priority" htmlFor="task-priority">
            <Select id="task-priority" value={values.priority} onChange={update('priority')}>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {titleCase(priority)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Status" htmlFor="task-status">
            <Select id="task-status" value={values.status} onChange={update('status')}>
              {TASK_STATUSES.map((status) => (
                <option key={status.value} value={status.value}>
                  {status.label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Estimate (hours)" htmlFor="task-estimate">
            <Input id="task-estimate" type="number" min={0} step="0.5" value={values.estimated_hours} onChange={update('estimated_hours')} placeholder="12" />
          </Field>
        </div>
        <div className="grid gap-3.5 sm:grid-cols-3">
          <Field label="Start date" required htmlFor="task-start">
            <Input id="task-start" type="date" value={values.start_date} onChange={update('start_date')} />
          </Field>
          <Field label="Due date" required htmlFor="task-due" hint={project ? `Project deadline ${project.deadline}` : undefined}>
            <Input id="task-due" type="date" value={values.due_date} onChange={update('due_date')} />
          </Field>
          <Field label="Weight" htmlFor="task-weight" hint="Effort weight for progress">
            <Input id="task-weight" type="number" min={0.1} step="0.5" value={values.weight} onChange={update('weight')} />
          </Field>
        </div>
        {error ? (
          <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </p>
        ) : null}
      </form>
    </Modal>
  );
}
