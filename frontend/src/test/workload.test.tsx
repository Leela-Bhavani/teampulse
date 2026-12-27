import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import WorkloadPage from '@/pages/WorkloadPage';
import { fakeUser, renderProviders } from '@/test/testUtils';
import { setToken } from '@/services/api';

const meMock = vi.fn();
const capacityMock = vi.fn();
const recommendationsMock = vi.fn();
const availabilityMock = vi.fn();
const projectsMock = vi.fn();
const usersMock = vi.fn();

vi.mock('@/services', () => ({
  authApi: { me: () => meMock(), login: vi.fn(), register: vi.fn(), logout: vi.fn().mockResolvedValue({ detail: 'ok' }) },
  projectsApi: { list: (...args: unknown[]) => projectsMock(...args) },
  usersApi: { list: (...args: unknown[]) => usersMock(...args) },
  workloadApi: {
    capacity: (...args: unknown[]) => capacityMock(...args),
    recommendations: (...args: unknown[]) => recommendationsMock(...args),
    availability: (...args: unknown[]) => availabilityMock(...args),
    apply: vi.fn().mockResolvedValue({ task_id: 't1', title: 'Catalogue service v2 API', assignee_name: 'Rohit Verma' }),
    addAvailability: vi.fn(),
    removeAvailability: vi.fn(),
  },
}));

vi.mock('@/context/RealtimeContext', () => ({
  useRealtime: () => ({ connected: true, subscribe: () => () => {}, lastEventAt: null }),
  useRealtimeRefresh: () => {},
  RealtimeProvider: ({ children }: { children: React.ReactNode }) => children,
}));

const capacityPayload = {
  project_id: 'p1',
  horizon_start: '2026-12-27',
  horizon_end: '2027-01-10',
  horizon_days: 14,
  priority_factors: { CRITICAL: 1.6, HIGH: 1.3, MEDIUM: 1.0, LOW: 0.7 },
  entries: [
    {
      user_id: 'u1',
      full_name: 'Sara Khan',
      role: 'DEVELOPER',
      avatar_color: '#111',
      open_tasks: 3,
      weighted_load_hours: 71.9,
      raw_estimate_hours: 48,
      utilisation: 149.8,
      status: 'OVERLOADED',
      capacity: { capacity_hours_per_week: 40, working_days: 10, gross_capacity_hours: 80, time_off_hours: 32, effective_capacity_hours: 48 },
      project_ids: ['p1'],
    },
    {
      user_id: 'u2',
      full_name: 'Rohit Verma',
      role: 'TEAM_LEADER',
      avatar_color: '#222',
      open_tasks: 1,
      weighted_load_hours: 13,
      raw_estimate_hours: 10,
      utilisation: 27,
      status: 'UNDERUTILISED',
      capacity: { capacity_hours_per_week: 40, working_days: 10, gross_capacity_hours: 80, time_off_hours: 32, effective_capacity_hours: 48 },
      project_ids: ['p1'],
    },
  ],
  totals: { people: 2, overloaded: 1, warning: 0, total_load_hours: 84.9, total_capacity_hours: 96 },
};

const recommendationsPayload = {
  scope: 'project',
  project_id: 'p1',
  generated_at: '2026-12-27T10:00:00Z',
  thresholds: { overload_percent: 100, target_percent: 85, min_gain_percent: 5 },
  summary: { generated: 1, actionable: 1, needs_escalation: 0, overloaded_people: 1 },
  recommendations: [
    {
      id: 'r1',
      kind: 'REASSIGN_TASK',
      task_id: 't1',
      task_title: 'Catalogue service v2 API',
      priority: 'CRITICAL',
      from_user_id: 'u1',
      from_user_name: 'Sara Khan',
      from_utilisation: 149.8,
      from_utilisation_after: 96.4,
      to_user_id: 'u2',
      to_user_name: 'Rohit Verma',
      to_utilisation: 27,
      to_utilisation_after: 54.2,
      reasons: [
        'Sara Khan is at 149.8% utilisation (71.9h weighted load across 3 open tasks vs 48.0h capacity over 14 days).',
        'Rohit Verma has 35.0h of headroom and the highest skill overlap for this task.',
      ],
      blockers: [],
      confidence: 0.82,
    },
  ],
};

function renderPage() {
  setToken('test-token');
  return render(renderProviders(<WorkloadPage />, ['/workload']));
}

describe('WorkloadPage', () => {
  it('shows weighted utilisation and the reasoning behind each recommendation', async () => {
    meMock.mockResolvedValue(fakeUser);
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    usersMock.mockResolvedValue({ items: [], total: 0 });
    availabilityMock.mockResolvedValue([]);
    capacityMock.mockResolvedValue(capacityPayload);
    recommendationsMock.mockResolvedValue(recommendationsPayload);

    renderPage();

    await waitFor(() => expect(screen.getAllByText(/149\.8%/).length).toBeGreaterThan(0));
    expect(screen.getAllByText('Overloaded').length).toBeGreaterThan(0);
    expect(screen.getAllByText(/−32h away/).length).toBe(2);
    expect(
      screen.getByText(/Sara Khan is at 149\.8% utilisation \(71\.9h weighted load across 3 open tasks vs 48\.0h capacity over 14 days\)\./),
    ).toBeInTheDocument();
    expect(screen.getByText(/never reassigns work automatically/i)).toBeInTheDocument();
  });

  it('only reassigns after explicit approval by a planner', async () => {
    meMock.mockResolvedValue(fakeUser);
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    usersMock.mockResolvedValue({ items: [], total: 0 });
    availabilityMock.mockResolvedValue([]);
    capacityMock.mockResolvedValue(capacityPayload);
    recommendationsMock.mockResolvedValue(recommendationsPayload);

    const { workloadApi } = await import('@/services');
    renderPage();

    await waitFor(() => expect(screen.getByRole('button', { name: /approve move/i })).toBeInTheDocument());
    // nothing is applied until the planner confirms
    expect(workloadApi.apply).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole('button', { name: /approve move/i }));
    await waitFor(() => expect(screen.getByText(/Approve this reassignment\?/i)).toBeInTheDocument());
    expect(workloadApi.apply).not.toHaveBeenCalled();

    const confirmButtons = screen.getAllByRole('button', { name: /reassign task/i });
    await userEvent.click(confirmButtons[confirmButtons.length - 1]);
    await waitFor(() => expect(workloadApi.apply).toHaveBeenCalledWith('t1', 'u2', undefined));
  });

  it('hides the approval action from developers', async () => {
    meMock.mockResolvedValue({ ...fakeUser, role: 'DEVELOPER' });
    projectsMock.mockResolvedValue({ items: [{ id: 'p1', key: 'AURORA', name: 'Aurora Commerce' }], total: 1 });
    usersMock.mockResolvedValue({ items: [], total: 0 });
    availabilityMock.mockResolvedValue([]);
    capacityMock.mockResolvedValue(capacityPayload);
    recommendationsMock.mockResolvedValue(recommendationsPayload);

    renderPage();

    await waitFor(() => expect(screen.getAllByText(/Catalogue service v2 API/).length).toBeGreaterThan(0));
    expect(screen.queryByRole('button', { name: /approve move/i })).not.toBeInTheDocument();
  });
});
