export type AuthUser = {
  id: number
  email: string
}

export type AuthResponse = {
  user: AuthUser
}

export type DocumentListItem = {
  id: number
  title: string
  category: string
  document_date: string | null
  original_filename: string
  mime_type: string
  extraction_status: string
  extraction_error: string | null
  page_count: number
  created_at: string
  reviewed_fact_count: number
}

export type DocumentPage = {
  page_no: number
  text: string
}

export type DocumentFact = {
  fact_id: string
  category: string
  label: string
  value: string
  unit: string
  event_date: string | null
  page_no: number
  snippet: string
  statement_type: string
  source_type: string
  review_status: string
}

export type DocumentDetail = DocumentListItem & {
  pages: DocumentPage[]
  facts: DocumentFact[]
  summary_available: boolean
}

export type DocumentUploadResponse = DocumentListItem & {
  already_present: boolean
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
  listDocuments: () => request<DocumentListItem[]>('/api/v1/documents'),
  getDocument: (id: number) => request<DocumentDetail>(`/api/v1/documents/${id}`),
  uploadDocument: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<DocumentUploadResponse>('/api/v1/documents', {
      method: 'POST',
      body: form,
    })
  },
  documentFileUrl: (id: number) => `/api/v1/documents/${id}/file`,
}
