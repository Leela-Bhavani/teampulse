import { useEffect, useState } from 'react';
import { Button, Field, Input, Modal, Select, Textarea } from '@/components/ui';
import { PRIORITIES } from '@/utils/constants';
import { titleCase } from '@/utils/format';
import { tasksApi } from '@/services';
import type { ProjectSummary, Task } from '@/types';

interface Props {
  open: boolean;
  onClose: () => void;
  onSubmit: (payload: Record<string, unknown>) => Promise<void>;
  projects: ProjectSummary[];
  defaultProjectId?: string;
}

export function BlockerFormModal({ open, onClose, onSubmit, projects, defaultProjectId }: Props) {
  const [values, setValues] = useState({
    project_id: defaultProjectId ?? '',
    task_id: '',
    title: '',
    description: '',
    severity: 'HIGH',
  });
  const [tasks, setTasks] = useState<Task[]>([]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setError(null);
    setValues({
      project_id: defaultProjectId ?? projects[0]?.id ?? '',
      task_id: '',
      title: '',
      description: '',
      severity: 'HIGH',
    });
  }, [open, defaultProjectId, projects]);

  useEffect(() => {
    if (!open || !values.project_id) return;
    let active = true;
    tasksApi
      .list({ project_id: values.project_id, page_size: 200 })
      .then((page) => active && setTasks(page.items))
      .catch(() => active && setTasks([]));
    return () => {
      active = false;
    };
  }, [open, values.project_id]);

  const update =
    (key: keyof typeof values) =>
    (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>) =>
      setValues((current) => ({ ...current, [key]: event.target.value }));

  const submit = async (event?: React.FormEvent) => {
    event?.preventDefault();
    if (!values.title.trim()) return setError('Describe the blocker in the title');
    if (!values.project_id) return setError('Select a project');
    setSaving(true);
    setError(null);
    try {
      await onSubmit({
        project_id: values.project_id,
        task_id: values.task_id || null,
        title: values.title.trim(),
        description: values.description || null,
        severity: values.severity,
      });
      onClose();
    } catch (err) {
      setError((err as Error).message || 'Could not report the blocker');
    } finally {
      setSaving(false);
    }
  };

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Report a blocker"
      description="Critical and high severity blockers notify the team leader and project manager immediately."
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="button" onClick={() => void submit()} loading={saving}>
            Report blocker
          </Button>
        </>
      }
    >
      <form id="blocker-form" onSubmit={submit} className="space-y-3.5">
        <Field label="Title" required htmlFor="blocker-title">
          <Input id="blocker-title" value={values.title} onChange={update('title')} placeholder="Payment provider sandbox outage" />
        </Field>
        <Field label="What is blocked?" htmlFor="blocker-description">
          <Textarea id="blocker-description" rows={3} value={values.description} onChange={update('description')} placeholder="Impact, workaround attempts, who owns it…" />
        </Field>
        <div className="grid gap-3.5 sm:grid-cols-2">
          <Field label="Project" required htmlFor="blocker-project">
            <Select id="blocker-project" value={values.project_id} onChange={update('project_id')}>
              <option value="">Select project…</option>
              {projects.map((project) => (
                <option key={project.id} value={project.id}>
                  {project.key} · {project.name}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Severity" htmlFor="blocker-severity">
            <Select id="blocker-severity" value={values.severity} onChange={update('severity')}>
              {PRIORITIES.map((priority) => (
                <option key={priority} value={priority}>
                  {titleCase(priority)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label="Linked task" htmlFor="blocker-task" hint="Optional">
          <Select id="blocker-task" value={values.task_id} onChange={update('task_id')}>
            <option value="">Not linked to a task</option>
            {tasks.map((task) => (
              <option key={task.id} value={task.id}>
                {task.title}
              </option>
            ))}
          </Select>
        </Field>
        {error ? (
          <p role="alert" className="rounded-lg bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:bg-rose-950/50 dark:text-rose-300">
            {error}
          </p>
        ) : null}
      </form>
    </Modal>
  );
}
