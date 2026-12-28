import { afterEach, describe, expect, it, vi } from 'vitest';
import { apiFetch, authStorage } from './client';

describe('klient API', () => {
  afterEach(() => {
    authStorage.clearToken();
    vi.unstubAllGlobals();
  });

  it('dokleja token Bearer do chronionego zapytania', async () => {
    authStorage.setToken('token-testowy');
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ items: [] }),
    });
    vi.stubGlobal('fetch', fetchMock);

    await apiFetch('/offers');

    const headers = fetchMock.mock.calls[0][1].headers as Headers;
    expect(headers.get('Authorization')).toBe('Bearer token-testowy');
  });

  it('czyści token po odpowiedzi 401', async () => {
    authStorage.setToken('wygasly');
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: false,
        status: 401,
        json: async () => ({ detail: 'Unauthorized' }),
      }),
    );

    await expect(apiFetch('/offers')).rejects.toMatchObject({ status: 401 });
    expect(authStorage.getToken()).toBeNull();
  });
});
