import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import SprintsPage from '@/pages/SprintsPage';
import { fakeUser, renderProviders } from '@/test/testUtils';
import { setToken } from '@/services/api';
import type { Sprint } from '@/types';

const meMock = vi.fn();
const listMock = vi.fn();
const backlogMock = vi.fn();
const velocityMock = vi.fn();
const detailMock = vi.fn();
const projectsMock = vi.fn();

vi.mock('@/services', () => ({
  authApi: { me: () => meMock(), login: vi.fn(), register: vi.fn(), logout: vi.fn().mockResolvedValue({ detail: 'ok' }) },
  projectsApi: { list: (...args: unknown[]) => projectsMock(...args) },
  sprintsApi: {
    list: (...args: unknown[]) => listMock(...args),
    get: (...args: unknown[]) => detailMock(...args),
    backlog: (...args: unknown[]) => backlogMock(...args),
    velocity: (...args: unknown[]) => velocityMock(...args),
    create: vi.fn(),
    activate: vi.fn(),
    complete: vi.fn(),
    remove: vi.fn(),
    assign: vi.fn(),
    removeTask: vi.fn(),
  },
}));

vi.mock('@/context/RealtimeContext', () => ({
  useRealtime: () => ({ connected: true, subscribe: () => () => {}, lastEventAt: null }),
  useRealtimeRefresh: () => {},
  RealtimeProvider: ({ children }: { children: React.ReactNode }) => children,
}));

const sprint: Sprint = {
  id: 'sprint-1',
  project_id: 'p1',
  name: 'Aurora Sprint 14',
  goal: 'Stabilise checkout',
  status: 'ACTIVE',
  start_date: '2026-12-01',
  end_date: '2026-12-14',
  capacity_hours: 320,
  committed_points: 21,
  completed_points: 8,
  carried_over_points: null,
  started_at: '2026-12-01T00:00:00Z',
  completed_at: null,
  total_points: 26,
  remaining_points: 18,
  progress: 30.8,
  task_count: 6,
  completed_task_count: 2,
  blocked_task_count: 0,
  days_total: 14,
  days_remaining: 5,
  time_elapsed_percent: 64.3,
  created_at: '2026-12-01T00:00:00Z',
};

function renderPage() {
  // a stored access token makes AuthContext hydrate the current user
  setToken('test-token');
  return render(renderProviders(<SprintsPage />, ['/sprints']));
}

describe('SprintsPage', () => {
  it('renders sprint metrics and burndown data from the API', async () => {
    meMock.mockResolvedValue(fakeUser);
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    listMock.mockResolvedValue([sprint]);
    backlogMock.mockResolvedValue({ project_id: 'p1', tasks: [], total: 0, open_points: 0 });
    velocityMock.mockResolvedValue({
      project_id: 'p1',
      sprints: [{ sprint_id: 's2', name: 'Aurora Sprint 13', committed_points: 20, completed_points: 18, completion_rate: 90 }],
      average_committed_points: 20,
      average_completed_points: 18,
      average_completion_rate: 90,
      completed_sprints: 1,
    });
    detailMock.mockResolvedValue({
      ...sprint,
      tasks: [],
      burndown: {
        sprint_id: 'sprint-1',
        points: [
          { date: '2026-12-01', remaining_points: 21, ideal_points: 21, completed_points: 0 },
          { date: '2026-12-07', remaining_points: 18, ideal_points: 12, completed_points: 3 },
        ],
        on_track: false,
      },
    });

    renderPage();

    // sprint row values are computed by the backend, so they must appear verbatim
    await waitFor(() => expect(screen.getAllByText('Aurora Sprint 14').length).toBeGreaterThan(0));
    expect(screen.getAllByText(/30\.8%/).length).toBeGreaterThan(0);
    expect(screen.getByText(/5 day\(s\) left/)).toBeInTheDocument();
    expect(await screen.findByText(/behind ideal pace/)).toBeInTheDocument();
    expect(screen.getAllByText('18 pts').length).toBeGreaterThan(0);
    expect(screen.getByRole('button', { name: /complete/i })).toBeInTheDocument();
  });

  it('keeps the planning actions away from plain developers', async () => {
    meMock.mockResolvedValue({ ...fakeUser, role: 'DEVELOPER' });
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    listMock.mockResolvedValue([sprint]);
    backlogMock.mockResolvedValue({ project_id: 'p1', tasks: [], total: 0, open_points: 0 });
    velocityMock.mockResolvedValue({ project_id: 'p1', sprints: [], completed_sprints: 0 });

    renderPage();

    await waitFor(() => expect(screen.getAllByText('Aurora Sprint 14').length).toBeGreaterThan(0));
    expect(screen.queryByRole('button', { name: /new sprint/i })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /complete/i })).not.toBeInTheDocument();
  });

  it('adds selected backlog tasks to the sprint through the API', async () => {
    meMock.mockResolvedValue(fakeUser);
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    listMock.mockResolvedValue([sprint]);
    backlogMock.mockResolvedValue({
      project_id: 'p1',
      total: 1,
      open_points: 5,
      tasks: [
        {
          id: 'task-9',
          title: 'Tune search relevance',
          priority: 'HIGH',
          status: 'TODO',
          weight: 5,
          due_date: '2026-12-20',
          assignee_name: null,
        },
      ],
    });
    velocityMock.mockResolvedValue({ project_id: 'p1', sprints: [], completed_sprints: 0 });
    detailMock.mockResolvedValue({ ...sprint, tasks: [] });

    const { sprintsApi } = await import('@/services');
    renderPage();

    await waitFor(() => expect(screen.getByText('Tune search relevance')).toBeInTheDocument());
    await userEvent.click(screen.getByRole('checkbox'));
    await userEvent.click(screen.getByRole('button', { name: /^add 1$/i }));

    await waitFor(() => expect(sprintsApi.assign).toHaveBeenCalledWith('sprint-1', ['task-9']));
  });
});
