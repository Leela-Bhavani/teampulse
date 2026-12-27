import { beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError, buildQuery, getToken, request, setToken } from '@/services/api';

describe('api client', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it('builds query strings and skips empty values', () => {
    expect(buildQuery({ a: 1, b: '', c: undefined, d: null })).toBe('?a=1');
    expect(buildQuery({ status: ['TODO', 'BLOCKED'] })).toBe('?status=TODO&status=BLOCKED');
    expect(buildQuery()).toBe('');
  });

  it('stores and clears the token', () => {
    setToken('abc');
    expect(getToken()).toBe('abc');
    setToken(null);
    expect(getToken()).toBeNull();
  });

  it('normalises backend errors into ApiError', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        text: async () =>
          JSON.stringify({ error: { code: 'dependency_cycle', message: 'Circular dependency detected', details: null } }),
      }),
    );

    await expect(request('/dependencies')).rejects.toMatchObject({
      status: 409,
      code: 'dependency_cycle',
      message: 'Circular dependency detected',
    });
  });

  it('reports network failures clearly', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('boom')));
    try {
      await request('/projects');
      throw new Error('should have thrown');
    } catch (error) {
      expect(error).toBeInstanceOf(ApiError);
      expect((error as ApiError).code).toBe('network_error');
    }
  });

  it('attaches the bearer token to requests', async () => {
    setToken('token-123');
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, text: async () => '{"ok":true}' });
    vi.stubGlobal('fetch', fetchMock);
    await request('/auth/me');
    const [, init] = fetchMock.mock.calls[0];
    expect((init.headers as Record<string, string>).Authorization).toBe('Bearer token-123');
  });
});
