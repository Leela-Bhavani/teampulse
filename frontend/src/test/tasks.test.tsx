import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { TaskFormModal } from '@/components/tasks/TaskFormModal';
import { KanbanBoard } from '@/components/tasks/KanbanBoard';
import { ThemeProvider } from '@/context/ThemeContext';
import { ToastProvider } from '@/context/ToastContext';
import { fakeTask } from '@/test/testUtils';
import type { Task, TaskBoard, TaskStatus } from '@/types';

vi.mock('@/services', () => ({
  teamsApi: { list: vi.fn().mockResolvedValue([]) },
  usersApi: { list: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }) },
  tasksApi: {
    comments: vi.fn().mockResolvedValue([]),
    dependencies: vi.fn().mockResolvedValue({ prerequisites: [], dependents: [], is_blocked: false, blocked_reason: null }),
    list: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }),
  },
  blockersApi: { list: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 20 }) },
}));

const project = {
  id: '55555555-5555-5555-5555-555555555555',
  key: 'ACME',
  name: 'Acme Storefront',
  description: null,
  status: 'ACTIVE' as const,
  priority: 'HIGH' as const,
  start_date: '2026-01-01',
  deadline: '2026-12-31',
  manager: { id: '1', full_name: 'PM', email: 'pm@x.com', role: 'PROJECT_MANAGER' as const, avatar_color: '#000' },
  progress: 10,
  task_count: 1,
  completed_tasks: 0,
  overdue_tasks: 0,
  open_blockers: 0,
  health_status: 'ON_TRACK' as const,
  team_count: 1,
  days_remaining: 20,
  created_at: '2026-01-01T00:00:00Z',
};

function wrap(ui: React.ReactNode) {
  return (
    <ThemeProvider>
      <ToastProvider>{ui}</ToastProvider>
    </ThemeProvider>
  );
}

describe('TaskFormModal', () => {
  it('blocks submission when the title is empty', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(wrap(<TaskFormModal open onClose={() => {}} onSubmit={onSubmit} projects={[project]} defaultProjectId={project.id} />));

    fireEvent.click(screen.getByRole('button', { name: /create task/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/title is required/i);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('submits a payload with the chosen values', async () => {
    const onSubmit = vi.fn().mockResolvedValue(undefined);
    render(wrap(<TaskFormModal open onClose={() => {}} onSubmit={onSubmit} projects={[project]} defaultProjectId={project.id} />));

    fireEvent.change(screen.getByLabelText(/^title/i), { target: { value: 'Wire up cart persistence' } });
    fireEvent.change(screen.getByLabelText(/priority/i), { target: { value: 'CRITICAL' } });
    fireEvent.click(screen.getByRole('button', { name: /create task/i }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    const payload = onSubmit.mock.calls[0][0] as Record<string, unknown>;
    expect(payload.title).toBe('Wire up cart persistence');
    expect(payload.priority).toBe('CRITICAL');
    expect(payload.project_id).toBe(project.id);
  });
});

describe('KanbanBoard', () => {
  const board: TaskBoard = {
    project_id: project.id,
    columns: {
      TODO: [fakeTask as unknown as Task],
      IN_PROGRESS: [],
      IN_REVIEW: [],
      COMPLETED: [],
      BLOCKED: [],
    },
  };

  it('renders every status column with its tasks', () => {
    render(wrap(<KanbanBoard board={board} onOpenTask={() => {}} onMove={vi.fn()} canDrag />));
    expect(screen.getByLabelText('To Do column')).toBeInTheDocument();
    expect(screen.getByLabelText('Blocked column')).toBeInTheDocument();
    expect(screen.getByText('Implement cart API')).toBeInTheDocument();
  });

  it('opens the task detail when a card is clicked', async () => {
    const onOpenTask = vi.fn();
    render(wrap(<KanbanBoard board={board} onOpenTask={onOpenTask} onMove={vi.fn()} canDrag />));
    await userEvent.click(screen.getByText('Implement cart API'));
    expect(onOpenTask).toHaveBeenCalledWith(expect.objectContaining({ id: fakeTask.id }));
  });

  it('persists a drop by calling onMove with the target status', async () => {
    const onMove = vi.fn().mockResolvedValue(undefined);
    render(wrap(<KanbanBoard board={board} onOpenTask={() => {}} onMove={onMove} canDrag />));

    const card = screen.getByText('Implement cart API').closest('article') as HTMLElement;
    fireEvent.dragStart(card);
    fireEvent.dragOver(screen.getByLabelText('In Progress column'));
    fireEvent.drop(screen.getByLabelText('In Progress column'));

    await waitFor(() => expect(onMove).toHaveBeenCalledTimes(1));
    expect(onMove.mock.calls[0][0].id).toBe(fakeTask.id);
    expect(onMove.mock.calls[0][1]).toBe<TaskStatus>('IN_PROGRESS');
  });
});
