import type { ReactNode } from 'react';
import { MemoryRouter } from 'react-router-dom';
import { AuthProvider } from '@/context/AuthContext';
import { ThemeProvider } from '@/context/ThemeContext';
import { ToastProvider } from '@/context/ToastContext';

export function renderProviders(ui: ReactNode, initialEntries: string[] = ['/']) {
  return (
    <MemoryRouter initialEntries={initialEntries}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>{ui}</AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>
  );
}

export const fakeUser = {
  id: '11111111-1111-1111-1111-111111111111',
  organization_id: '22222222-2222-2222-2222-222222222222',
  email: 'pm@acme.example.com',
  full_name: 'Paul Manager',
  role: 'PROJECT_MANAGER' as const,
  job_title: 'Program Manager',
  is_active: true,
  avatar_color: '#4f46e5',
  created_at: '2026-01-01T00:00:00Z',
};

export const fakeDeveloper = {
  ...fakeUser,
  id: '33333333-3333-3333-3333-333333333333',
  email: 'dev@acme.example.com',
  full_name: 'Dev Dan',
  role: 'DEVELOPER' as const,
};

export const fakeTask = {
  id: '44444444-4444-4444-4444-444444444444',
  project_id: '55555555-5555-5555-5555-555555555555',
  project_name: 'Acme Storefront',
  project_key: 'ACME',
  team_id: null,
  team_name: 'Backend Squad',
  title: 'Implement cart API',
  description: null,
  assignee: null,
  created_by: { id: fakeUser.id, full_name: fakeUser.full_name, email: fakeUser.email, role: fakeUser.role, avatar_color: '#4f46e5' },
  priority: 'HIGH' as const,
  status: 'TODO' as const,
  start_date: '2026-01-01',
  due_date: '2026-01-10',
  estimated_hours: 8,
  actual_hours: null,
  progress: 0,
  weight: 1,
  position: 0,
  is_overdue: false,
  dependency_count: 0,
  blocked_by_count: 0,
  open_blockers: 0,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  completed_at: null,
};
