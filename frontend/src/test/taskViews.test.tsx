import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import TasksPage from '@/pages/TasksPage';
import { fakeTask, fakeUser, renderProviders } from '@/test/testUtils';
import { setToken } from '@/services/api';
import type { TaskBoard } from '@/types';

const meMock = vi.fn();
const projectsMock = vi.fn();
const boardMock = vi.fn();
const listMock = vi.fn();

vi.mock('@/services', () => ({
  authApi: { me: () => meMock(), login: vi.fn(), register: vi.fn(), logout: vi.fn().mockResolvedValue({ detail: 'ok' }) },
  projectsApi: { list: (...args: unknown[]) => projectsMock(...args) },
  teamsApi: { list: vi.fn().mockResolvedValue([]) },
  usersApi: { list: vi.fn().mockResolvedValue({ items: [], total: 0, page: 1, page_size: 200 }) },
  tasksApi: {
    board: (...args: unknown[]) => boardMock(...args),
    list: (...args: unknown[]) => listMock(...args),
    move: vi.fn(),
    create: vi.fn(),
    update: vi.fn(),
    remove: vi.fn(),
    comments: vi.fn().mockResolvedValue([]),
    dependencies: vi.fn().mockResolvedValue({ prerequisites: [], dependents: [], is_blocked: false, blocked_reason: null }),
  },
  blockersApi: { list: vi.fn().mockResolvedValue({ items: [], total: 0 }) },
  githubApi: { taskLinks: vi.fn().mockResolvedValue({ links: [], suggestions: [], task_reference: 'TP-12345678' }) },
}));

vi.mock('@/context/RealtimeContext', () => ({
  useRealtime: () => ({ connected: true, subscribe: () => () => {}, lastEventAt: null }),
  useRealtimeRefresh: () => {},
  RealtimeProvider: ({ children }: { children: React.ReactNode }) => children,
}));

const board: TaskBoard = {
  project_id: fakeTask.project_id,
  columns: {
    TODO: [fakeTask],
    IN_PROGRESS: [],
    IN_REVIEW: [],
    COMPLETED: [],
    BLOCKED: [],
  },
};

describe('TasksPage view switching', () => {
  it('fetches the list view when it is opened, even if filters did not change', async () => {
    meMock.mockResolvedValue(fakeUser);
    projectsMock.mockResolvedValue({ items: [{ id: fakeTask.project_id, key: 'ACME', name: 'Acme Storefront' }], total: 1 });
    boardMock.mockResolvedValue(board);
    listMock.mockResolvedValue({ items: [fakeTask], total: 1, page: 1, page_size: 25 });
    setToken('test-token');

    render(renderProviders(<TasksPage />, ['/tasks']));

    // the board loads first and the list endpoint is not called yet
    await waitFor(() => expect(boardMock).toHaveBeenCalled());
    await waitFor(() => expect(screen.getAllByText('Implement cart API').length).toBeGreaterThan(0));
    expect(listMock).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: /^List$/ }));

    await waitFor(() => expect(listMock).toHaveBeenCalled());
    await waitFor(() => expect(screen.getAllByText('Implement cart API').length).toBeGreaterThan(0));
    expect(screen.queryByText(/No tasks match these filters/i)).not.toBeInTheDocument();
  });
});
