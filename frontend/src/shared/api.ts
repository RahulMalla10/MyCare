export type AuthUser = {
  id: number
  email: string
}

export type AuthResponse = {
  user: AuthUser
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers = new Headers(options.headers)
  if (method !== 'GET') {
    headers.set('X-MyCare-Request', '1')
  }

  const response = await fetch(path, {
    ...options,
    headers,
    credentials: 'include',
  })
  const body = await response.json().catch(() => ({ detail: 'The request could not be completed.' }))
  if (!response.ok) {
    throw new Error(typeof body.detail === 'string' ? body.detail : 'The request could not be completed.')
  }
  return body as T
}

export const api = {
  health: () => request<{ status: string }>('/api/v1/health'),
  me: () => request<AuthResponse>('/api/v1/auth/me'),
  register: (email: string, password: string, confirmation: string) =>
    request<AuthResponse>('/api/v1/auth/register', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, confirmation }),
    }),
  login: (email: string, password: string) =>
    request<AuthResponse>('/api/v1/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    }),
  logout: () =>
    request<{ status: string }>('/api/v1/auth/logout', {
      method: 'POST',
    }),
}
