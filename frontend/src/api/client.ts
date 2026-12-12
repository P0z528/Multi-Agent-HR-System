const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000';
const TOKEN_STORAGE_KEY = 'hr_assistant_token';

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

export const authStorage = {
  getToken: (): string | null => localStorage.getItem(TOKEN_STORAGE_KEY),
  setToken: (token: string): void => localStorage.setItem(TOKEN_STORAGE_KEY, token),
  clearToken: (): void => localStorage.removeItem(TOKEN_STORAGE_KEY),
};

export async function apiFetch<T>(
  endpoint: string,
  options: RequestInit = {},
  skipAuth = false,
): Promise<T> {
  const headers = new Headers(options.headers);
  const token = authStorage.getToken();

  if (!skipAuth && token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  if (!(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers,
  });

  if (response.status === 401 && !skipAuth) {
    authStorage.clearToken();
    window.dispatchEvent(new Event('auth:unauthorized'));
  }

  if (!response.ok) {
    let detail = `Błąd HTTP ${response.status}`;
    try {
      const data = await response.json();
      if (typeof data?.detail === 'string') {
        detail = data.detail;
      }
    } catch {
      detail = `Błąd HTTP ${response.status}`;
    }
    throw new ApiError(response.status, detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }

  return (await response.json()) as T;
}

export async function apiFetchBlob(endpoint: string): Promise<Blob> {
  const headers = new Headers();
  const token = authStorage.getToken();
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  const response = await fetch(`${API_BASE_URL}${endpoint}`, { headers });

  if (response.status === 401) {
    authStorage.clearToken();
    window.dispatchEvent(new Event('auth:unauthorized'));
  }

  if (!response.ok) {
    throw new ApiError(response.status, 'Nie udało się pobrać pliku CV.');
  }

  return await response.blob();
}
