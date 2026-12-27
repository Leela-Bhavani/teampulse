import { beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import { Route, Routes } from 'react-router-dom';
import { MemoryRouter } from 'react-router-dom';
import { ProtectedRoute } from '@/components/layout/ProtectedRoute';
import { AuthProvider } from '@/context/AuthContext';
import { ThemeProvider } from '@/context/ThemeContext';
import { ToastProvider } from '@/context/ToastContext';
import { fakeUser } from '@/test/testUtils';
import { setToken } from '@/services/api';

const meMock = vi.fn();

vi.mock('@/services', () => ({
  authApi: {
    me: () => meMock(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn().mockResolvedValue({ detail: 'ok' }),
  },
}));

function renderAt(path: string, roles?: ('ADMIN' | 'PROJECT_MANAGER' | 'TEAM_LEADER' | 'DEVELOPER')[]) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <ThemeProvider>
        <ToastProvider>
          <AuthProvider>
            <Routes>
              <Route path="/login" element={<p>login page</p>} />
              <Route path="/dashboard" element={<p>dashboard page</p>} />
              <Route
                path="/protected"
                element={
                  <ProtectedRoute roles={roles}>
                    <p>secret content</p>
                  </ProtectedRoute>
                }
              />
            </Routes>
          </AuthProvider>
        </ToastProvider>
      </ThemeProvider>
    </MemoryRouter>,
  );
}

describe('ProtectedRoute', () => {
  beforeEach(() => {
    setToken('test-token');
  });

  it('redirects unauthenticated visitors to the login page', async () => {
    meMock.mockRejectedValue(new Error('unauthenticated'));
    renderAt('/protected');
    await waitFor(() => expect(screen.getByText('login page')).toBeInTheDocument());
  });

  it('renders the protected content for authenticated users', async () => {
    meMock.mockResolvedValue(fakeUser);
    renderAt('/protected');
    expect(await screen.findByText('secret content')).toBeInTheDocument();
  });

  it('redirects users whose role is not allowed', async () => {
    meMock.mockResolvedValue(fakeUser); // PROJECT_MANAGER
    renderAt('/protected', ['ADMIN']);
    expect(await screen.findByText('dashboard page')).toBeInTheDocument();
  });
});
