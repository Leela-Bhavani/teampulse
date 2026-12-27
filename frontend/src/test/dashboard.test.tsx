import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import DashboardPage from '@/pages/DashboardPage';
import { AuthProvider } from '@/context/AuthContext';
import { ToastProvider } from '@/context/ToastContext';
import { ThemeProvider } from '@/context/ThemeContext';
import { fakeUser } from '@/test/testUtils';
import type { DashboardData } from '@/types';

const meMock = vi.fn();
const dashboardMock = vi.fn();

vi.mock('@/services', () => ({
  analyticsApi: { dashboard: (...args: unknown[]) => dashboardMock(...args), workload: vi.fn(), projectHealth: vi.fn() },
  authApi: { me: () => meMock(), login: vi.fn(), register: vi.fn(), logout: vi.fn().mockResolvedValue({ detail: 'ok' }) },
}));

vi.mock('@/context/RealtimeContext', () => ({
  useRealtime: () => ({ connected: true, subscribe: () => () => {}, lastEventAt: null }),
  useRealtimeRefresh: () => {},
  RealtimeProvider: ({ children }: { children: React.ReactNode }) => children,
}));

const dashboardPayload: DashboardData = {
  scope: 'manager',
  metrics: {
    total_projects: 3,
    active_projects: 2,
    completed_projects: 1,
    projects_at_risk: 1,
    projects_delayed: 0,
    overall_progress: 62.5,
    total_tasks: 40,
    completed_tasks: 25,
    pending_tasks: 8,
    in_progress_tasks: 5,
    in_review_tasks: 1,
    blocked_tasks: 1,
    overdue_tasks: 3,
    open_blockers: 2,
    critical_blockers: 1,
    completion_rate: 62.5,
    team_members: 11,
    upcoming_deadlines: 4,
    my_assigned_tasks: 0,
    my_overdue_tasks: 0,
    remaining_effort_hours: 120,
  },
  task_status_breakdown: [
    { key: 'TODO', count: 8 },
    { key: 'IN_PROGRESS', count: 5 },
    { key: 'IN_REVIEW', count: 1 },
    { key: 'COMPLETED', count: 25 },
    { key: 'BLOCKED', count: 1 },
  ],
  priority_breakdown: [
    { key: 'LOW', count: 4 },
    { key: 'MEDIUM', count: 10 },
    { key: 'HIGH', count: 20 },
    { key: 'CRITICAL', count: 6 },
  ],
  project_status_breakdown: [{ key: 'ACTIVE', count: 2 }],
  completion_trend: [{ date: '2026-01-01', created: 3, completed: 1 }],
  team_progress: [{ team_id: 't1', team_name: 'Backend Squad', project_name: 'Acme', progress: 62.5, task_count: 20, completed_tasks: 12, open_blockers: 1 }],
  member_progress: [{ user_id: 'u1', full_name: 'Dev Dan', avatar_color: '#000', progress: 70, assigned_tasks: 6, completed_tasks: 4, overdue_tasks: 1, estimated_hours: 12, is_overloaded: false }],
  upcoming_deadlines: [
    { task_id: 'task-1', title: 'Ship checkout', project_name: 'Acme', due_date: '2026-02-01', days_left: 3, assignee: 'Dev Dan', priority: 'HIGH', status: 'IN_PROGRESS' },
  ],
  projects_at_risk: [
    {
      id: 'p1',
      key: 'CHKOUT',
      name: 'One-Page Checkout',
      status: 'ACTIVE',
      progress: 41,
      health: {
        status: 'AT_RISK',
        score: 62,
        reasons: ['3 task(s) are past their due date.', '1 critical blocker(s) remain unresolved.'],
        recommendations: ['Escalate critical blockers to the project manager and assign an owner.'],
        metrics: { progress: 41, expected_progress: 55, overdue_tasks: 3, critical_blockers: 1 },
      },
    },
  ],
  recent_activity: [
    {
      id: 'a1',
      action: 'TASK_CREATED',
      entity_type: 'task',
      entity_id: 'task-1',
      summary: 'Paul Manager created task "Ship checkout"',
      old_value: null,
      new_value: 'TODO',
      project_id: 'p1',
      actor: { id: '1', full_name: 'Paul Manager', email: 'pm@x.com', role: 'PROJECT_MANAGER', avatar_color: '#000' },
      created_at: '2026-01-02T10:00:00Z',
    },
  ],
};

function renderDashboard() {
  return render(
    <MemoryRouter initialEntries={['/dashboard']}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <DashboardPage />
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );
}

describe('DashboardPage', () => {
  it('renders KPI values coming from the API', async () => {
    meMock.mockResolvedValue(fakeUser);
    dashboardMock.mockResolvedValue(dashboardPayload);
    renderDashboard();

    await waitFor(() => expect(screen.getAllByText(/62.5%/).length).toBeGreaterThan(0));
    expect(screen.getByText('Active projects')).toBeInTheDocument();
    expect(screen.getByText('Open blockers')).toBeInTheDocument();
    expect(screen.getByText(/3 task\(s\) are past their due date/)).toBeInTheDocument();
    expect(screen.getByText(/Portfolio view/i)).toBeInTheDocument();
  });

  it('shows an actionable error state when the API fails', async () => {
    meMock.mockResolvedValue(fakeUser);
    const { ApiError } = await import('@/services/api');
    dashboardMock.mockRejectedValue(new ApiError(500, 'internal_error', 'Analytics service unavailable'));
    renderDashboard();

    expect(await screen.findByRole('alert')).toHaveTextContent(/analytics service unavailable/i);
    expect(screen.getByRole('button', { name: /try again/i })).toBeInTheDocument();
  });
});
