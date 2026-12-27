import { describe, expect, it, vi, beforeEach } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import LoginPage from '@/pages/LoginPage';
import { renderProviders, fakeUser } from '@/test/testUtils';
import { ApiError } from '@/services/api';

const loginMock = vi.fn();

vi.mock('@/services', () => ({
  authApi: {
    login: (...args: unknown[]) => loginMock(...args),
    register: vi.fn(),
    me: vi.fn().mockRejectedValue(new Error('no session')),
    logout: vi.fn().mockResolvedValue({ detail: 'ok' }),
  },
}));

describe('LoginPage', () => {
  beforeEach(() => {
    loginMock.mockReset();
    localStorage.clear();
  });

  it('renders the sign-in form with demo hints', () => {
    render(renderProviders(<LoginPage />));
    expect(screen.getByRole('heading', { name: /sign in to your workspace/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/work email/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/password/i)).toBeInTheDocument();
    expect(screen.getByText(/demo accounts/i)).toBeInTheDocument();
  });

  it('shows the API error message when credentials are rejected', async () => {
    loginMock.mockRejectedValue(new ApiError(401, 'unauthorized', 'Incorrect email or password'));
    render(renderProviders(<LoginPage />));

    fireEvent.change(screen.getByLabelText(/work email/i), { target: { value: 'pm@acme.example.com' } });
    fireEvent.change(screen.getByLabelText(/password/i), { target: { value: 'wrong-password' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    expect(await screen.findByRole('alert')).toHaveTextContent(/incorrect email or password/i);
  });

  it('submits the entered credentials', async () => {
    loginMock.mockResolvedValue({ access_token: 'token', token_type: 'bearer', expires_in: 3600, user: fakeUser });
    render(renderProviders(<LoginPage />));

    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => expect(loginMock).toHaveBeenCalledTimes(1));
    const [email, password] = loginMock.mock.calls[0];
    expect(String(email)).toContain('@');
    expect(String(password).length).toBeGreaterThan(0);
  });
});
