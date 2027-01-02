export type AuthUser = {
  id: number
  email: string
  created_at: string
}

export type AuthResponse = {
  user: AuthUser
}

export type AuthSessionResponse = {
  user: AuthUser | null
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

export type PatientProfile = {
  id: number
  full_name: string | null
  birth_year: number | null
  date_of_birth: string | null
  emergency_contact: string | null
  version: number
  source_type: 'PATIENT_ENTERED'
}

export type ProfileUpdate = Pick<PatientProfile, 'full_name' | 'date_of_birth' | 'emergency_contact' | 'version'>

export type HistoryKind = 'illness' | 'allergy' | 'family_history' | 'symptom'

export type HistoryEntry = {
  id: number
  kind: HistoryKind
  title: string
  details: string | null
  start_date: string | null
  end_date: string | null
  version: number
  created_at: string
  updated_at: string
  source_type: 'PATIENT_ENTERED'
}

export type HistoryEntryInput = Pick<HistoryEntry, 'kind' | 'title' | 'details' | 'start_date' | 'end_date'>

export type PatientMedicine = {
  id: number
  name: string
  strength: string | null
  frequency: string | null
  still_taking: boolean
  version: number
  created_at: string
  updated_at: string
  source_type: 'PATIENT_ENTERED'
}

export type PatientMedicineInput = Pick<PatientMedicine, 'name' | 'strength' | 'frequency' | 'still_taking'>

export type MedicineStatus = 'current' | 'historical' | 'discontinued' | 'uncertain'

export type MedicineSource = {
  fact_id: string
  document_id: number
  document_title: string
  document_date: string | null
  page_no: number
}

export type MedicineRecord = {
  fact_id: string
  label: string
  value: string
  unit: string
  event_date: string | null
  action: string
  snippet: string
  statement_type: string
  source: MedicineSource
}

export type DocumentMedicine = {
  name: string
  status: MedicineStatus
  needs_confirmation: boolean
  latest_instruction: MedicineRecord | null
  status_evidence: MedicineRecord | null
  instruction_history: MedicineRecord[]
  patient_reports: MedicineRecord[]
  course_end_date: string | null
}

export type MedicineDifference = {
  name: string
  patient_strength: string | null
  patient_frequency: string | null
  patient_still_taking: boolean
  documented_strength: string | null
  documented_frequency: string | null
  documented_status: MedicineStatus | null
}

export type UnreviewedMedicineMention = {
  name: string
  excerpt: string
  source: {
    document_id: number
    document_title: string
    document_date: string | null
    page_no: number
  }
}

export type MedicineReminderSuggestion = {
  medicine_name: string
  instruction_quote: string
  instruction_date: string | null
  date_quote: string | null
  timing_quote: string | null
  suggested_time: string | null
  frequency_quote: string | null
  suggested_recurrence: CalendarRecurrence | null
  source: UnreviewedMedicineMention['source']
}

export type MedicineReminderFinding = {
  kind: 'active' | 'stopped' | 'changed' | 'uncertain'
  instruction_quote: string
  instruction_date: string | null
  date_quote: string | null
  timing_quote: string | null
  suggested_time: string | null
  frequency_quote: string | null
  suggested_recurrence: CalendarRecurrence | null
  source: UnreviewedMedicineMention['source']
}

export type MedicineReminderAnalysis = {
  suggestion: MedicineReminderSuggestion | null
  findings: MedicineReminderFinding[]
  review_required: boolean
  incomplete_pages: number[]
  scan_complete: boolean
}

export type MedicineListResponse = {
  medicines: DocumentMedicine[]
  unreviewed_mentions: UnreviewedMedicineMention[]
  patient_medicines: PatientMedicine[]
  comparison: {
    missing: string[]
    extra: string[]
    different: MedicineDifference[]
  }
}

export type StripCheckInput = {
  name: string
  strength: string | null
}

export type StripCheckResult = {
  verdict: 'not_found' | 'stopped' | 'course_finished' | 'current' | 'current_check' | 'old_strength' | 'strength_unknown'
  message: string
  medicine: DocumentMedicine | null
}

export type Habits = {
  id: number
  activity: string | null
  tobacco: string | null
  alcohol: string | null
  notes: string | null
  version: number
  updated_at: string
  source_type: 'PATIENT_ENTERED'
}

export type HabitsUpdate = Pick<Habits, 'activity' | 'tobacco' | 'alcohol' | 'notes' | 'version'>

export type DoctorVisit = {
  id: number
  institution_name: string
  doctor_name: string
  visit_date: string
  follow_up_needed: boolean
  follow_up_date: string | null
  follow_up_notes: string | null
  version: number
  created_at: string
  updated_at: string
  source_type: 'PATIENT_ENTERED'
}

export type DoctorVisitInput = Pick<
  DoctorVisit,
  'institution_name' | 'doctor_name' | 'visit_date' | 'follow_up_needed' | 'follow_up_date' | 'follow_up_notes'
>

export type CalendarEventType = 'medicine' | 'appointment' | 'task'
export type CalendarRecurrence = 'once' | 'daily' | 'weekly'

export type CalendarEvent = {
  id: number
  event_type: CalendarEventType
  title: string
  notes: string | null
  start_date: string
  start_time: string | null
  recurrence: CalendarRecurrence
  repeat_days: number[]
  recurrence_end_date: string | null
  patient_medicine_id: number | null
  version: number
  created_at: string
  updated_at: string
}

export type CalendarEventInput = Pick<
  CalendarEvent,
  | 'event_type'
  | 'title'
  | 'notes'
  | 'start_date'
  | 'start_time'
  | 'recurrence'
  | 'repeat_days'
  | 'recurrence_end_date'
  | 'patient_medicine_id'
>

export type CalendarOccurrence = {
  event_id: number
  occurrence_date: string
  completed_at: string
}

export type CalendarListResponse = {
  events: CalendarEvent[]
  completions: CalendarOccurrence[]
}

export type CalendarCompletionResponse = {
  event_id: number
  occurrence_date: string
  completed: boolean
  completed_at: string | null
}

export type PatientRecordFactSource = {
  document_id: number
  document_title: string
  document_date: string | null
  page_no: number
  review_status?: string
}

export type PatientRecordFact = {
  fact_id: string
  category: string
  label: string
  value: string
  unit: string
  event_date: string | null
  date_quote?: string | null
  snippet: string
  statement_type: string
  source_type: string
  review_status: string
  source: PatientRecordFactSource
  sources?: PatientRecordFactSource[]
}

export type PatientRecords = {
  profile: PatientProfile | null
  document_count: number
  facts: PatientRecordFact[]
  history_entries: HistoryEntry[]
  patient_medicines: PatientMedicine[]
  doctor_visits: DoctorVisit[]
}

export type AnalyzedHealthResult = {
  result_id: string
  category: 'laboratory' | 'measurement'
  label: string
  value: string
  unit: string
  event_date: string | null
  date_quote: string | null
  quote: string
  source: PatientRecordFactSource
}

export type IncompleteHealthDocument = {
  document_id: number
  document_title: string
  reason: string
}

export type PatientDocumentAnalysis = {
  documents_scanned: number
  pages_scanned: number
  results: AnalyzedHealthResult[]
  incomplete_documents: IncompleteHealthDocument[]
  unverified_result_count: number
}

export type PatientDocumentAnalysisProgress = {
  stage: 'preparing_documents' | 'reading_chunks' | 'checking_sources' | 'finalizing'
  current: number
  total: number
}

export type AssistantSession = {
  id: number
  title: string
  created_at: string
  updated_at: string
}

export type AssistantSource = {
  citation_id: string
  source_type: string
  source_date: string | null
  document_id: number | null
  page_no: number | null
  patient_entry_type: string | null
  patient_entry_id: string | null
  label: string
  excerpt: string
}

export type AssistantMessage = {
  id: number
  role: 'user' | 'assistant'
  content: string
  verification_status: 'not_applicable' | 'verified' | 'verification_failed' | 'urgent_notice' | 'abstained'
  created_at: string
  sources: AssistantSource[]
}

export type AssistantTurn = {
  session_id: number
  user_message: AssistantMessage
  assistant_message: AssistantMessage
}

function responseError(body: unknown): string {
  if (typeof body !== 'object' || body === null || !('detail' in body)) {
    return 'The request could not be completed.'
  }

  const detail = body.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item: unknown) => {
        if (typeof item !== 'object' || item === null || !('msg' in item)) return ''
        const message = typeof item.msg === 'string' ? item.msg : ''
        const location = 'loc' in item && Array.isArray(item.loc)
          ? item.loc.filter((part: unknown): part is string | number => typeof part === 'string' || typeof part === 'number')
          : []
        const field = location.slice(1).join('.')
        return field ? `${field}: ${message}` : message
      })
      .filter(Boolean)
    if (messages.length > 0) return messages.join(' ')
  }
  return 'The request could not be completed.'
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const headers = new Headers(options.headers)
  if (method !== 'GET') {
    headers.set('X-MyCare-Request', '1')
  }

  let response: Response
  try {
    response = await fetch(path, {
      ...options,
      headers,
      credentials: 'include',
    })
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("MyCare couldn't reach the server. Check your connection and try again.")
    }
    throw error
  }
  const body = await response.json().catch(() => ({ detail: 'The request could not be completed.' }))
  if (!response.ok) {
    throw new Error(responseError(body))
  }
  return body as T
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

function isInteger(value: unknown): value is number {
  return typeof value === 'number' && Number.isInteger(value)
}

function isPatientDocumentAnalysis(value: unknown): value is PatientDocumentAnalysis {
  return isRecord(value)
    && isInteger(value.documents_scanned)
    && isInteger(value.pages_scanned)
    && Array.isArray(value.results)
    && Array.isArray(value.incomplete_documents)
    && isInteger(value.unverified_result_count)
}

function isAnalysisProgressStage(value: unknown): value is PatientDocumentAnalysisProgress['stage'] {
  return value === 'preparing_documents'
    || value === 'reading_chunks'
    || value === 'checking_sources'
    || value === 'finalizing'
}

async function analyzePatientDocuments(
  onProgress?: (progress: PatientDocumentAnalysisProgress) => void,
): Promise<PatientDocumentAnalysis> {
  let response: Response
  try {
    response = await fetch('/api/v1/patient-records/analyze-documents/progress', {
      method: 'POST',
      headers: { 'X-MyCare-Request': '1' },
      credentials: 'include',
    })
  } catch (error) {
    if (error instanceof TypeError) {
      throw new Error("MyCare couldn't reach the server. Check your connection and try again.")
    }
    throw error
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(responseError(body))
  }
  if (!response.body) {
    throw new Error('The document analysis progress stream is unavailable.')
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let result: PatientDocumentAnalysis | null = null

  function consumeEvent(block: string) {
    const data = block
      .split(/\r?\n/)
      .filter((line) => line.startsWith('data:'))
      .map((line) => line.slice(5).trimStart())
      .join('\n')
    if (!data) return

    const event: unknown = JSON.parse(data)
    if (!isRecord(event) || typeof event.type !== 'string') {
      throw new Error('The document analysis stream returned an invalid event.')
    }
    if (event.type === 'progress') {
      if (
        !isAnalysisProgressStage(event.stage)
        || !isInteger(event.current)
        || !isInteger(event.total)
      ) {
        throw new Error('The document analysis stream returned invalid progress.')
      }
      onProgress?.({
        stage: event.stage,
        current: event.current,
        total: event.total,
      })
      return
    }
    if (event.type === 'result') {
      if (!isPatientDocumentAnalysis(event.data)) {
        throw new Error('The document analysis stream returned an invalid result.')
      }
      result = event.data
      return
    }
    if (event.type === 'error' && typeof event.message === 'string') {
      throw new Error(event.message)
    }
    throw new Error('The document analysis stream returned an unknown event.')
  }

  try {
    while (true) {
      const { done, value } = await reader.read()
      buffer += decoder.decode(value, { stream: !done })
      buffer = buffer.replace(/\r\n/g, '\n')
      let boundary = buffer.indexOf('\n\n')
      while (boundary >= 0) {
        consumeEvent(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        boundary = buffer.indexOf('\n\n')
      }
      if (done) break
    }
    if (buffer.trim()) consumeEvent(buffer)
  } finally {
    reader.releaseLock()
  }

  if (!result) {
    throw new Error('Document analysis ended before results were returned.')
  }
  return result
}

export const api = {
  health: () => request<{ status: string }>('/api/v1/health'),
  me: () => request<AuthResponse>('/api/v1/auth/me'),
  session: () => request<AuthSessionResponse>('/api/v1/auth/session'),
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
  deactivateAccount: () =>
    request<{ status: string }>('/api/v1/auth/account', { method: 'DELETE' }),
  listDocuments: () => request<DocumentListItem[]>('/api/v1/documents'),
  getDocument: (id: number) => request<DocumentDetail>(`/api/v1/documents/${id}`),
  updateDocument: (id: number, update: Pick<DocumentListItem, 'title' | 'category' | 'document_date'>) =>
    request<DocumentListItem>(`/api/v1/documents/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    }),
  deleteDocument: (id: number) =>
    request<{ status: string }>(`/api/v1/documents/${id}`, { method: 'DELETE' }),
  deleteDocuments: (ids: number[]) =>
    request<{ status: string; deleted_count: number }>('/api/v1/documents', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ document_ids: ids }),
    }),
  uploadDocument: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<DocumentUploadResponse>('/api/v1/documents', {
      method: 'POST',
      body: form,
    })
  },
  replaceDocumentFile: (id: number, file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<DocumentListItem>(`/api/v1/documents/${id}/file`, {
      method: 'PUT',
      body: form,
    })
  },
  documentFileUrl: (id: number) => `/api/v1/documents/${id}/file`,
  getProfile: () => request<PatientProfile>('/api/v1/profile'),
  updateProfile: (update: ProfileUpdate) =>
    request<PatientProfile>('/api/v1/profile', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    }),
  listHistory: () => request<HistoryEntry[]>('/api/v1/history'),
  createHistory: (entry: HistoryEntryInput) =>
    request<HistoryEntry>('/api/v1/history', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(entry),
    }),
  updateHistory: (id: number, entry: HistoryEntryInput & { version: number }) =>
    request<HistoryEntry>(`/api/v1/history/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(entry),
    }),
  deleteHistory: (id: number, version: number) =>
    request<{ status: string }>(`/api/v1/history/${id}?version=${version}`, { method: 'DELETE' }),
  listPatientMedicines: () => request<PatientMedicine[]>('/api/v1/my-medicines'),
  createPatientMedicine: (medicine: PatientMedicineInput) =>
    request<PatientMedicine>('/api/v1/my-medicines', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(medicine),
    }),
  updatePatientMedicine: (id: number, medicine: PatientMedicineInput & { version: number }) =>
    request<PatientMedicine>(`/api/v1/my-medicines/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(medicine),
    }),
  deletePatientMedicine: (id: number, version: number) =>
    request<{ status: string }>(`/api/v1/my-medicines/${id}?version=${version}`, { method: 'DELETE' }),
  listMedicines: () => request<MedicineListResponse>('/api/v1/medicines'),
  analyzeMedicineReminder: (requestBody: {
    document_id: number
    medicine_name: string
  }) =>
    request<MedicineReminderAnalysis>('/api/v1/medicines/reminder-suggestions', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(requestBody),
    }),
  checkMedicine: (check: StripCheckInput) =>
    request<StripCheckResult>('/api/v1/medicines/check', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(check),
    }),
  getHabits: () => request<Habits>('/api/v1/habits'),
  updateHabits: (update: HabitsUpdate) =>
    request<Habits>('/api/v1/habits', {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    }),
  listDoctorVisits: () => request<DoctorVisit[]>('/api/v1/doctor-visits'),
  patientRecords: () => request<PatientRecords>('/api/v1/patient-records'),
  analyzePatientDocuments,
  createDoctorVisit: (visit: DoctorVisitInput) =>
    request<DoctorVisit>('/api/v1/doctor-visits', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(visit),
    }),
  updateDoctorVisit: (id: number, visit: DoctorVisitInput & { version: number }) =>
    request<DoctorVisit>(`/api/v1/doctor-visits/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(visit),
    }),
  deleteDoctorVisit: (id: number, version: number) =>
    request<{ status: string }>(`/api/v1/doctor-visits/${id}?version=${version}`, { method: 'DELETE' }),
  listCalendar: (startDate: string, endDate: string) => {
    const query = new URLSearchParams({ start_date: startDate, end_date: endDate })
    return request<CalendarListResponse>(`/api/v1/calendar?${query}`)
  },
  createCalendarEvent: (event: CalendarEventInput) =>
    request<CalendarEvent>('/api/v1/calendar', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(event),
    }),
  updateCalendarEvent: (id: number, event: CalendarEventInput & { version: number }) =>
    request<CalendarEvent>(`/api/v1/calendar/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(event),
    }),
  deleteCalendarEvent: (id: number, version: number) =>
    request<{ status: string }>(`/api/v1/calendar/${id}?version=${version}`, { method: 'DELETE' }),
  setCalendarOccurrence: (id: number, occurrenceDate: string, completed: boolean) =>
    request<CalendarCompletionResponse>(`/api/v1/calendar/${id}/occurrences/${occurrenceDate}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ occurrence_date: occurrenceDate, completed }),
    }),
  listAssistantSessions: () => request<AssistantSession[]>('/api/v1/assistant/sessions'),
  getAssistantSession: (id: number) =>
    request<{ session: AssistantSession; messages: AssistantMessage[] }>(`/api/v1/assistant/sessions/${id}`),
  sendAssistantMessage: (
    content: string,
    sessionId: number | null,
    documentIds?: number[],
  ) =>
    request<AssistantTurn>('/api/v1/assistant/messages', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        content,
        session_id: sessionId,
        ...(documentIds ? { document_ids: documentIds } : {}),
      }),
    }),
  clearAssistantMessages: () =>
    request<{ status: string }>('/api/v1/assistant/messages', { method: 'DELETE' }),
}
