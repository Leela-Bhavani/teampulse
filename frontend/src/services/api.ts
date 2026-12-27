/**
 * Thin fetch wrapper around the TeamPulse REST API.
 * - attaches the JWT from localStorage
 * - normalises the backend error envelope into ApiError
 * - broadcasts `teampulse:unauthorized` so the app can log the user out on 401
 */
export const TOKEN_KEY = 'teampulse.token';
export const REFRESH_KEY = 'teampulse.refresh';

export class ApiError extends Error {
  status: number;
  code: string;
  details?: unknown;

  constructor(status: number, code: string, message: string, details?: unknown) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function getToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function setToken(token: string | null) {
  try {
    if (token) localStorage.setItem(TOKEN_KEY, token);
    else localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage unavailable (private mode) - ignore */
  }
}

export function getRefreshToken(): string | null {
  try {
    return localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}

/**
 * Persist the credential pair. Access tokens are short-lived (30 min by default) and are rotated
 * transparently by `request()`; the refresh token is opaque and rotates on every use.
 */
export function setTokens(access: string | null, refresh?: string | null) {
  setToken(access);
  try {
    if (refresh) localStorage.setItem(REFRESH_KEY, refresh);
    else if (refresh === null) localStorage.removeItem(REFRESH_KEY);
  } catch {
    /* storage unavailable - the session simply will not survive a reload */
  }
}

export function clearTokens() {
  setToken(null);
  try {
    localStorage.removeItem(REFRESH_KEY);
  } catch {
    /* ignore */
  }
}

const API_BASE = (import.meta as any).env?.VITE_API_URL ?? '/api';

//: single-flight refresh so concurrent 401s trigger exactly one rotation
let refreshInFlight: Promise<string | null> | null = null;

async function rotateRefreshToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;
  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
      if (!response.ok) {
        clearTokens();
        return null;
      }
      const data = await response.json();
      setTokens(data.access_token, data.refresh_token);
      return data.access_token as string;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

type Query = Record<string, string | number | boolean | undefined | null | (string | number)[]>;

export function buildQuery(params?: Query): string {
  if (!params) return '';
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return;
    if (Array.isArray(value)) {
      value.forEach((item) => search.append(key, String(item)));
    } else {
      search.append(key, String(value));
    }
  });
  const qs = search.toString();
  return qs ? `?${qs}` : '';
}

export async function request<T>(
  path: string,
  options: { method?: string; body?: unknown; params?: Query; signal?: AbortSignal; _retried?: boolean } = {},
): Promise<T> {
  const { method = 'GET', body, params, signal, _retried = false } = options;
  const headers: Record<string, string> = { Accept: 'application/json' };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  if (body !== undefined) headers['Content-Type'] = 'application/json';

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}${buildQuery(params)}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if ((error as Error).name === 'AbortError') throw error;
    throw new ApiError(0, 'network_error', 'Cannot reach the TeamPulse API. Is the backend running?');
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let payload: any = null;
  if (text) {
    try {
      payload = JSON.parse(text);
    } catch {
      payload = { detail: text };
    }
  }

  if (!response.ok) {
    // Access token expired? Rotate it once and replay the original request transparently.
    const isAuthCall = path.startsWith('/auth/');
    if (response.status === 401 && !_retried && !isAuthCall && getRefreshToken()) {
      const fresh = await rotateRefreshToken();
      if (fresh) {
        return request<T>(path, { ...options, _retried: true });
      }
    }
    if (response.status === 401) {
      window.dispatchEvent(new CustomEvent('teampulse:unauthorized'));
    }
    const envelope = payload?.error ?? {};
    const message =
      envelope.message ??
      (typeof payload?.detail === 'string' ? payload.detail : 'Something went wrong') ??
      'Request failed';
    throw new ApiError(response.status, envelope.code ?? `http_${response.status}`, message, envelope.details);
  }

  return payload as T;
}

export const api = {
  get: <T>(path: string, params?: Query, signal?: AbortSignal) => request<T>(path, { params, signal }),
  post: <T>(path: string, body?: unknown) => request<T>(path, { method: 'POST', body }),
  patch: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PATCH', body }),
  put: <T>(path: string, body?: unknown) => request<T>(path, { method: 'PUT', body }),
  del: <T>(path: string, params?: Query) => request<T>(path, { method: 'DELETE', params }),
};
