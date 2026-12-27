import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { ApiError, clearTokens, getRefreshToken, getToken, setTokens } from '@/services/api';
import { authApi, type LoginResponse } from '@/services';
import type { Role, User } from '@/types';

interface AuthContextValue {
  user: User | null;
  token: string | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<User>;
  register: (payload: Record<string, unknown>) => Promise<User>;
  logout: () => Promise<void>;
  refreshUser: () => Promise<void>;
  updateUser: (user: User) => void;
  hasRole: (...roles: Role[]) => boolean;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [token, setTokenState] = useState<string | null>(getToken());
  const [loading, setLoading] = useState(Boolean(getToken()));

  const applySession = useCallback((session: LoginResponse) => {
    // store the rotating credential pair, not just the access token
    setTokens(session.access_token, session.refresh_token ?? null);
    setTokenState(session.access_token);
    setUser(session.user);
  }, []);

  const logout = useCallback(async () => {
    try {
      // revoke the refresh-token family server-side before discarding it locally
      if (getToken()) await authApi.logout({ refresh_token: getRefreshToken() });
    } catch {
      /* logging out locally is enough even if the audit call fails */
    }
    clearTokens();
    setTokenState(null);
    setUser(null);
  }, []);

  const refreshUser = useCallback(async () => {
    if (!getToken()) {
      setLoading(false);
      return;
    }
    try {
      const me = await authApi.me();
      setUser(me);
    } catch (error) {
      if (error instanceof ApiError && (error.status === 401 || error.status === 403)) {
        clearTokens();
        setTokenState(null);
        setUser(null);
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  useEffect(() => {
    const handler = () => {
      clearTokens();
      setTokenState(null);
      setUser(null);
    };
    window.addEventListener('teampulse:unauthorized', handler);
    return () => window.removeEventListener('teampulse:unauthorized', handler);
  }, []);

  const login = useCallback(
    async (email: string, password: string) => {
      const session = await authApi.login(email, password);
      applySession(session);
      return session.user;
    },
    [applySession],
  );

  const register = useCallback(
    async (payload: Record<string, unknown>) => {
      const session = await authApi.register(payload);
      applySession(session);
      return session.user;
    },
    [applySession],
  );

  const value = useMemo<AuthContextValue>(
    () => ({
      user,
      token,
      loading,
      login,
      register,
      logout,
      refreshUser,
      updateUser: setUser,
      hasRole: (...roles: Role[]) => Boolean(user && roles.includes(user.role)),
    }),
    [user, token, loading, login, register, logout, refreshUser],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used inside AuthProvider');
  return context;
}
