import { useEffect, useState } from 'react';
import { Button, Field, Input, Modal, Select, Textarea } from '@/components/ui';
import { PRIORITIES, PROJECT_STATUSES, PROJECT_STATUS_LABEL } from '@/utils/constants';
import { titleCase } from '@/utils/format';
import { usersApi } from '@/services';
import type { ProjectDetail, ProjectSummary, User } from '@/types';

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: Record<string, unknown>) => Promise<void>;
  project?: ProjectSummary | ProjectDetail | null;
  canAssignManager: boolean;
}

const today = () => new Date().toISOString().slice(0, 10);
const inDays = (days: number) => new Date(Date.now() + days * 86_400_000).toISOString().slice(0, 10);

export function ProjectFormModal({ open, onClose, onSubmit, project, canAssignManager }: Props) {
  const [values, setValues] = useState({
    key: '',
    name: '',
    description: '',
    manager_id: '',
    start_date: today(),
    deadline: inDays(60),
    priority: 'MEDIUM',
    status: 'PLANNING',
  });
  const [managers, setManagers] = useState<User[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setValues({
      key: project?.key ?? '',
      name: project?.name ?? '',
      description: project?.description ?? '',
      manager_id: project?.manager?.id ?? '',
      start_date: project?.start_date ?? today(),
      deadline: project?.deadline ?? inDays(60),
      priority: project?.priority ?? 'MEDIUM',
      status: project?.status ?? 'PLANNING',
    });
    if (canAssignManager) {
      usersApi
        .list({ page_size: 200 })
        .then((page) => setManagers(page.items.filter((user) => ['PROJECT_MANAGER', 'ADMIN'].includes(user.role))))
        .catch(() => setManagers([]));
    }
  }, [open, project, canAssignManager]);

  const update =
    (key: keyof typeof values) =>
    (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setValues((current) => ({ ...current, [key]: event.target.value }));

  const submit = async (event?: React.FormEvent) => {
    event?.preventDefault();
    setError(null);
    if (!values.name.trim()) return setError('A project name is required');
    if (!project && !/^[A-Z0-9-]{2,12}$/.test(values.key)) return setError('Key must be 2-12 uppercase letters, digits or dashes');
    if (values.deadline < values.start_date) return setError('Deadline must be after the start date');
    setSaving(true);
    try {
      const payload: Record<string, unknown> = {
        name: values.name.trim(),
        description: values.description || null,
        start_date: values.start_date,
        deadline: values.deadline,
        priority: values.priority,
        status: values.status,
      };
      if (values.manager_id) payload.manager_id = values.manager_id;
      if (!project) payload.key = values.key.toUpperCase();
      await onSubmit(payload);
      onClose();
    } catch (err) {
      setError((err as Error).message || 'Could not save the project');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={project ? 'Edit project' : 'Create project'}
      description="Projects aggregate team progress, blockers and health into a single view."
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="button" onClick={() => void submit()} loading={saving}>
            {project ? 'Save changes' : 'Create project'}
          </Button>
        </>
      }
    >
      <form id="project-form" onSubmit={submit} className="space-y-3.5">
        <div className="grid gap-3.5 sm:grid-cols-3">
          <Field label="Key" required={!project} htmlFor="project-key" hint="2-12 chars">
            <Input id="project-key" value={values.key} onChange={update('key')} disabled={Boolean(project)} placeholder="AURORA" className="uppercase" />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Name" required htmlFor="project-name">
              <Input id="project-name" value={values.name} onChange={update('name')} placeholder="Aurora Commerce Platform" />
            </Field>
          </div>
        </div>
        <Field label="Description" htmlFor="project-description">
          <Textarea id="project-description" rows={3} value={values.description} onChange={update('description')} placeholder="Scope, goals and delivery context" />
        </Field>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Start date" required htmlFor="project-start">
            <Input id="project-start" type="date" value={values.start_date} onChange={update('start_date')} />
          </Field>
          <Field label="Deadline" required htmlFor="project-deadline">
            <Input id="project-deadline" type="date" value={values.deadline} onChange={update('deadline')} />
          </Field>
        </div>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Priority" htmlFor="project-priority">
            <Select id="project-priority" value={values.priority} onChange={update('priority')}>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {titleCase(priority)}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Status" htmlFor="project-status">
            <Select id="project-status" value={values.status} onChange={update('status')}>
              {PROJECT_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {PROJECT_STATUS_LABEL[status]}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        {canAssignManager ? (
          <Field label="Project manager" htmlFor="project-manager" hint="Defaults to you when left blank">
            <Select id="project-manager" value={values.manager_id} onChange={update('manager_id')}>
              <option value="">Assign to me</option>
              {managers.map((manager) => (
                <option key={manager.id} value={manager.id}>
                  {manager.full_name}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}
        {error ? (
          <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </p>
        ) : null}
      </form>
    </Modal>
  );
}
