import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { api } from '../../shared/api'
import type { PatientRecords } from '../../shared/api'
import { localDateString } from '../../shared/patientRecords'
import { DashboardPage } from './DashboardPage'
import { HealthTimelinePage } from '../timeline/HealthTimelinePage'
import { PatientVisitSheetPage } from '../visit/PatientVisitSheetPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

function dateAfter(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return localDateString(date)
}

const records: PatientRecords = {
  profile: {
    id: 4,
    full_name: 'Example Patient',
    birth_year: 1980,
    date_of_birth: '1980-04-12',
    emergency_contact: null,
    version: 1,
    source_type: 'PATIENT_ENTERED',
  },
  document_count: 2,
  facts: [
    {
      fact_id: 'LAB-1',
      category: 'lab',
      label: 'HbA1c',
      value: '8.1',
      unit: '%',
      event_date: '2026-02-10',
      snippet: 'HbA1c 8.1 (H)',
      statement_type: 'measured_result',
      source_type: 'DOCUMENT_EXTRACTED',
      review_status: 'reviewed',
      source: {
        document_id: 10,
        document_title: 'Lab report',
        document_date: '2026-02-10',
        page_no: 1,
      },
    },
    {
      fact_id: 'BP-1',
      category: 'measurement',
      label: 'February blood pressure',
      value: '148/92 mmHg',
      unit: 'mmHg',
      event_date: '2026-02-10',
      snippet: 'Blood pressure 148/92 mmHg.',
      statement_type: 'measured_result',
      source_type: 'DOCUMENT_EXTRACTED',
      review_status: 'reviewed',
      source: {
        document_id: 11,
        document_title: 'Visit note',
        document_date: '2026-02-10',
        page_no: 1,
      },
    },
    {
      fact_id: 'BP-2',
      category: 'measurement',
      label: 'Later blood pressure',
      value: '126/78 mmHg',
      unit: 'mmHg',
      event_date: '2026-11-10',
      snippet: 'Blood pressure 126/78 mmHg.',
      statement_type: 'quoted_result',
      source_type: 'DOCUMENT_EXTRACTED',
      review_status: 'reviewed',
      source: {
        document_id: 12,
        document_title: 'Follow-up note',
        document_date: '2026-11-10',
        page_no: 1,
      },
    },
    {
      fact_id: 'MED-1',
      category: 'medicine',
      label: 'Medicine instruction',
      value: '10 mg once daily',
      unit: 'mg',
      event_date: '2026-02-10',
      snippet: 'Example medicine 10 mg once daily.',
      statement_type: 'clinician_instruction',
      source_type: 'DOCUMENT_EXTRACTED',
      review_status: 'reviewed',
      source: {
        document_id: 11,
        document_title: 'Visit note',
        document_date: '2026-02-10',
        page_no: 1,
      },
    },
  ],
  history_entries: [
    {
      id: 1,
      kind: 'allergy',
      title: 'Pollen',
      details: 'Patient-reported seasonal allergy.',
      start_date: null,
      end_date: null,
      version: 1,
      created_at: '2026-02-10T10:00:00',
      updated_at: '2026-02-10T10:00:00',
      source_type: 'PATIENT_ENTERED',
    },
  ],
  patient_medicines: [
    {
      id: 1,
      name: 'Example medicine',
      strength: '10 mg',
      frequency: 'As reported by patient',
      still_taking: true,
      version: 1,
      created_at: '2026-02-10T10:00:00',
      updated_at: '2026-02-10T10:00:00',
      source_type: 'PATIENT_ENTERED',
    },
  ],
  doctor_visits: [
    {
      id: 1,
      institution_name: 'City Clinic',
      doctor_name: 'Dr. Lee',
      visit_date: '2026-11-10',
      follow_up_needed: true,
      follow_up_date: dateAfter(7),
      follow_up_notes: 'Bring test results.',
      version: 1,
      created_at: '2026-11-10T10:00:00',
      updated_at: '2026-11-10T10:00:00',
      source_type: 'PATIENT_ENTERED',
    },
  ],
}

describe('patient portal Part E pages', () => {
  it('shows sourced dashboard counts and upcoming follow-up links', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue(records)
    const onNavigate = vi.fn()
    render(<DashboardPage onNavigate={onNavigate} />)

    expect(await screen.findByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy()
    const counts = screen.getByRole('region', { name: 'Your record counts' })
    expect(within(counts).getByText('2')).toBeTruthy()
    expect(within(counts).getByText('documents')).toBeTruthy()
    expect(screen.getByText('Dr. Lee · City Clinic')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Health timeline/ }))
    fireEvent.click(screen.getByRole('button', { name: /Visit sheet/ }))
    expect(onNavigate).toHaveBeenNthCalledWith(1, 'timeline')
    expect(onNavigate).toHaveBeenNthCalledWith(2, 'visit')
  })

  it('shows dated lab sources, recorded measurement trends, and patient-entered events', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue(records)
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { name: 'Health timeline' })).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' })).getByText('8.1%')).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' })).getByText('HbA1c')).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' }))
      .getByRole('link', { name: /Lab report · page 1/ })).toBeTruthy()
    const trends = screen.getByRole('region', { name: 'Recorded trends' })
    expect(within(trends).getByText('Blood pressure')).toBeTruthy()
    expect(within(trends).getByText('148/92 mmHg')).toBeTruthy()
    expect(within(trends).getByText('126/78 mmHg')).toBeTruthy()
    expect(screen.getByText(/Patient-entered · not clinician-verified/)).toBeTruthy()
  })

  it('keeps patient reports and dated medicine records distinct on the printable sheet', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue(records)
    const print = vi.spyOn(window, 'print').mockImplementation(() => undefined)
    render(<PatientVisitSheetPage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { name: 'Your visit sheet' })).toBeTruthy()
    expect(screen.getByText('Example Patient')).toBeTruthy()
    expect(screen.getByText('Example medicine')).toBeTruthy()
    expect(screen.getByText(/patient-reported · not clinician-verified/i)).toBeTruthy()
    expect(screen.getByText(/Dated medicine record · not confirmation of what to take now/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Print visit sheet' }))
    expect(print).toHaveBeenCalledOnce()
  })

  it('keeps a new account dashboard empty and explains how to begin', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue({
      profile: null,
      document_count: 0,
      facts: [],
      history_entries: [],
      patient_medicines: [],
      doctor_visits: [],
    })
    render(<DashboardPage onNavigate={vi.fn()} />)

    expect(await screen.findByText(/Your records are empty/)).toBeTruthy()
    const counts = screen.getByRole('region', { name: 'Your record counts' })
    expect(within(counts).getAllByText('0')).toHaveLength(3)
    expect(within(counts).getByText('documents')).toBeTruthy()
  })

  it('shows a dashboard load error and can retry', async () => {
    const loadRecords = vi.spyOn(api, 'patientRecords')
      .mockRejectedValueOnce(new Error('Records are unavailable.'))
      .mockResolvedValue(records)
    render(<DashboardPage onNavigate={vi.fn()} />)

    expect((await screen.findByRole('alert')).textContent).toContain('Records are unavailable.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy())
    expect(loadRecords).toHaveBeenCalledTimes(2)
  })
})
