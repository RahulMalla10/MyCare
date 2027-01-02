import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { api } from '../../shared/api'
import type { PatientDocumentAnalysis, PatientRecords } from '../../shared/api'
import { ConfirmationProvider } from '../../shared/ConfirmationDialog'
import { localDateString } from '../../shared/patientRecords'
import { DashboardPage } from './DashboardPage'
import { HealthTimelinePage } from '../timeline/HealthTimelinePage'
import { PatientVisitSheetPage } from '../visit/PatientVisitSheetPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

beforeEach(() => {
  vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [], completions: [] })
  vi.spyOn(api, 'listPatientMedicines').mockResolvedValue([])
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
    render(<MemoryRouter><ConfirmationProvider><DashboardPage onNavigate={onNavigate} /></ConfirmationProvider></MemoryRouter>)

    expect(await screen.findByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy()
    const counts = screen.getByRole('region', { name: 'Your record counts' })
    expect(within(counts).getByText('2')).toBeTruthy()
    expect(within(counts).getByText('documents')).toBeTruthy()
    const measurements = screen.getByRole('region', { name: 'Latest recorded measurements' })
    expect(within(measurements).getByText('126/78 mmHg')).toBeTruthy()
    expect(within(measurements).getAllByText(/Event date ·/)).toHaveLength(2)
    expect(within(measurements).getByRole('link', { name: 'Follow-up note · page 1' })).toBeTruthy()
    expect(screen.getByText('Dr. Lee · City Clinic')).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: /Health timeline/ }))
    fireEvent.click(screen.getByRole('button', { name: /Visit sheet/ }))
    expect(onNavigate).toHaveBeenNthCalledWith(1, 'timeline')
    expect(onNavigate).toHaveBeenNthCalledWith(2, 'visit')
  })

  it('shows dated lab sources, recorded measurement trends, and patient-entered events', async () => {
    const repeatedLabRecords: PatientRecords = {
      ...records,
      facts: [
        ...records.facts,
        {
          ...records.facts[0],
          fact_id: 'LAB-2',
          value: '7.6',
          event_date: '2026-05-12',
          snippet: 'HbA1c 7.6%',
          source: {
            document_id: 13,
            document_title: 'Follow-up lab',
            document_date: '2026-05-12',
            page_no: 2,
          },
        },
      ],
    }
    vi.spyOn(api, 'patientRecords').mockResolvedValue(repeatedLabRecords)
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    expect(await screen.findByRole('heading', { name: 'Health timeline' })).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' })).getByText('8.1%')).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' })).getAllByText('HbA1c')).toHaveLength(2)
    expect(within(screen.getByRole('region', { name: 'Laboratory results' }))
      .getByRole('link', { name: /Lab report · page 1/ })).toBeTruthy()
    const trends = screen.getByRole('region', { name: 'Recorded trends' })
    expect(within(trends).getByText('Blood pressure')).toBeTruthy()
    expect(within(trends).getByText('148/92 mmHg')).toBeTruthy()
    expect(within(trends).getByText('126/78 mmHg')).toBeTruthy()
    expect(within(trends).getByRole('img', { name: /Blood pressure in mmHg/ })).toBeTruthy()
    expect(within(trends).getByRole('img', { name: /HbA1c in %/ })).toBeTruthy()
    expect(within(trends).getByText('7.6%')).toBeTruthy()
    expect(within(trends).getByRole('link', { name: 'Follow-up lab · page 2' })).toBeTruthy()
    expect(screen.getByText(/Patient-entered · not clinician-verified/)).toBeTruthy()
  })

  it('analyzes uploaded documents and charts source-verified local-AI lab results', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue(records)
    const analysis: PatientDocumentAnalysis = {
      documents_scanned: 2,
      pages_scanned: 4,
      incomplete_documents: [],
      unverified_result_count: 0,
      results: [
        {
          result_id: 'document-20-page-2-result-1',
          category: 'laboratory',
          label: 'HbA1c',
          value: '7.2 (H)',
          unit: '%',
          event_date: '2026-05-12',
          date_quote: '12 May 2026',
          quote: 'HbA1c 7.2 (H) %',
          source: {
            document_id: 20,
            document_title: 'Uploaded lab report',
            document_date: null,
            page_no: 2,
          },
        },
        {
          result_id: 'document-21-page-1-result-1',
          category: 'laboratory',
          label: 'HbA1c',
          value: '6.8',
          unit: '%',
          event_date: null,
          date_quote: null,
          quote: 'HbA1c 6.8 %',
          source: {
            document_id: 21,
            document_title: 'Undated lab report',
            document_date: null,
            page_no: 1,
          },
        },
        {
          result_id: 'document-20-page-1-result-2',
          category: 'measurement',
          label: 'Pulse',
          value: '82',
          unit: 'per minute',
          event_date: '2026-02-10',
          date_quote: '10 February 2026',
          quote: 'Pulse 82 per minute',
          source: {
            document_id: 20,
            document_title: 'Uploaded visit note',
            document_date: null,
            page_no: 1,
          },
        },
      ],
    }
    const analyze = vi.spyOn(api, 'analyzePatientDocuments').mockResolvedValue(analysis)
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    fireEvent.click(await screen.findByRole('button', { name: 'Analyze all uploaded documents' }))

    expect(await screen.findByText('Results found by local AI · verify in source')).toBeTruthy()
    expect(screen.getAllByRole('link', { name: 'Uploaded lab report · page 2' })).toHaveLength(2)
    const trends = screen.getByRole('region', { name: 'Recorded trends' })
    const hba1cTrend = within(trends).getByRole('region', { name: 'HbA1c' })
    const hba1cChart = within(hba1cTrend).getByRole('img', { name: /HbA1c in %/ })
    expect(hba1cChart).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Laboratory results' })).getByText('6.8%')).toBeTruthy()
    const laboratoryResults = screen.getByRole('region', { name: 'Laboratory results' })
    expect(within(laboratoryResults).queryByText('Pulse')).toBeNull()
    expect(within(trends).getByText('Pulse')).toBeTruthy()
    expect(within(trends).getByText('82 per minute')).toBeTruthy()
    expect(within(hba1cTrend).getByText(/X-axis: event date, or document date/)).toBeTruthy()
    expect(screen.getByText(/Scanned 2 documents and 4 pages/)).toBeTruthy()
    expect(analyze).toHaveBeenCalledOnce()
    expect(within(trends).getAllByRole('button', { name: 'Enlarge graph' })).toHaveLength(2)

    const markers = hba1cChart.querySelectorAll('circle')
    expect(markers.length).toBeGreaterThan(1)
    fireEvent.mouseEnter(markers[1])
    const tooltip = within(hba1cTrend).getByRole('status')
    expect(tooltip.textContent).toContain('7.2')
    expect(tooltip.textContent).toContain('Uploaded lab report · page 2')

    fireEvent.click(within(hba1cTrend).getByRole('button', { name: 'Enlarge graph' }))
    const dialog = within(hba1cTrend).getByRole('dialog', { name: 'Expanded HbA1c trend graph' })
    expect(within(dialog).getByRole('button', { name: 'Close enlarged graph' })).toBeTruthy()
    fireEvent.keyDown(dialog, { key: 'Escape' })
    expect(within(hba1cTrend).queryByRole('dialog')).toBeNull()
    expect(within(hba1cTrend).getByRole('button', { name: 'Enlarge graph' })).toBeTruthy()
  })

  it('keeps trend values listed when a numeric chart cannot be built safely', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue({
      ...records,
      facts: records.facts.map((fact) => fact.fact_id === 'BP-2'
        ? { ...fact, value: 'about 126/78 mmHg' }
        : fact),
    })
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    const trends = await screen.findByRole('region', { name: 'Recorded trends' })
    expect(within(trends).getByText('about 126/78 mmHg')).toBeTruthy()
    expect(within(trends).queryByRole('img', { name: /Blood pressure in mmHg/ })).toBeNull()
  })

  it('charts same-day blood-pressure readings and labels both axes', async () => {
    vi.spyOn(api, 'patientRecords').mockResolvedValue({
      ...records,
      facts: records.facts.map((fact) => fact.fact_id.startsWith('BP-')
        ? {
          ...fact,
          event_date: null,
          source: { ...fact.source, document_date: '2026-02-10' },
        }
        : fact),
    })
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    const trends = await screen.findByRole('region', { name: 'Recorded trends' })
    const bloodPressure = within(trends).getByRole('region', { name: 'Blood pressure' })
    const chart = within(bloodPressure).getByRole('img', { name: /Blood pressure in mmHg/ })
    expect(chart.querySelectorAll('circle')).toHaveLength(4)
    expect(within(bloodPressure).getByText(/X-axis: event date, or document date/)).toBeTruthy()
    expect(within(bloodPressure).getByText(/Y-axis: Blood pressure \(mmHg\)/)).toBeTruthy()

    fireEvent.mouseEnter(chart.querySelector('circle')!)
    expect(within(bloodPressure).getByRole('status').textContent).toContain(
      'Document date; event date not recorded',
    )
  })

  it('merges an exact reading repeated as a month-only citation and preserves admission/discharge context', async () => {
    const exactMayReading = {
      ...records.facts[2],
      label: 'Blood pressure',
      value: '138/86 mmHg',
      event_date: '2026-05-12',
      date_quote: '12 May 2026',
    }
    const copiedMayReading = {
      ...exactMayReading,
      fact_id: 'BP-COPY',
      event_date: null,
      date_quote: 'May 2026',
      snippet: 'May 2026: blood pressure 138/86 mmHg.',
      source: {
        document_id: 14,
        document_title: 'November outpatient note',
        document_date: '2026-11-10',
        page_no: 3,
      },
    }
    const temperatureFacts = [
      {
        ...records.facts[1],
        fact_id: 'TEMP-ADMISSION',
        category: 'measurement',
        label: 'Temperature on admission',
        value: '38.7',
        unit: 'C',
        event_date: '2026-05-12',
        snippet: 'Temperature on admission 38.7 C.',
      },
      {
        ...records.facts[1],
        fact_id: 'TEMP-DISCHARGE',
        category: 'measurement',
        label: 'Temperature at discharge',
        value: '36.9',
        unit: 'C',
        event_date: '2026-05-12',
        snippet: 'Temperature at discharge 36.9 C.',
      },
    ]
    vi.spyOn(api, 'patientRecords').mockResolvedValue({
      ...records,
      facts: [
        ...records.facts.filter((fact) => fact.fact_id !== 'BP-2'),
        exactMayReading,
        copiedMayReading,
        ...temperatureFacts,
      ],
    })
    render(<HealthTimelinePage onNavigate={vi.fn()} />)

    const trends = await screen.findByRole('region', { name: 'Recorded trends' })
    const bloodPressure = within(trends).getByRole('region', { name: 'Blood pressure' })
    expect(within(bloodPressure).getAllByText('138/86 mmHg')).toHaveLength(1)
    expect(within(bloodPressure).getByRole('link', { name: 'Follow-up note · page 1' })).toBeTruthy()
    expect(within(bloodPressure).getByRole('link', { name: 'November outpatient note · page 3' })).toBeTruthy()
    const bloodPressureChart = within(bloodPressure).getByRole('img', { name: /Blood pressure in mmHg/ })
    const bloodPressurePoints = bloodPressureChart.querySelectorAll('circle')
    expect(bloodPressurePoints).toHaveLength(4)
    fireEvent.mouseEnter(bloodPressurePoints[1])
    const bloodPressureTooltip = within(bloodPressure).getByRole('status')
    expect(bloodPressureTooltip.textContent).toContain('Follow-up note · page 1')
    expect(bloodPressureTooltip.textContent).toContain('November outpatient note · page 3')

    const temperature = within(trends).getByRole('region', { name: 'Temperature' })
    expect(within(temperature).getByText('Temperature on admission')).toBeTruthy()
    expect(within(temperature).getByText('Temperature at discharge')).toBeTruthy()
    expect(within(temperature).getByText('38.7 C')).toBeTruthy()
    expect(within(temperature).getByText('36.9 C')).toBeTruthy()
    const temperatureChart = within(temperature).getByRole('img', { name: /Temperature in C/ })
    const temperaturePoints = temperatureChart.querySelectorAll('circle')
    expect(temperaturePoints).toHaveLength(2)
    fireEvent.mouseEnter(temperaturePoints[0])
    expect(within(temperature).getByRole('status').textContent).toContain('Temperature on admission')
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
    render(<MemoryRouter><ConfirmationProvider><DashboardPage onNavigate={vi.fn()} /></ConfirmationProvider></MemoryRouter>)

    expect(await screen.findByText(/Your records are empty/)).toBeTruthy()
    const counts = screen.getByRole('region', { name: 'Your record counts' })
    expect(within(counts).getAllByText('0')).toHaveLength(4)
    expect(within(counts).getByText('documents')).toBeTruthy()
  })

  it('shows a dashboard load error and can retry', async () => {
    const loadRecords = vi.spyOn(api, 'patientRecords')
      .mockRejectedValueOnce(new Error('Records are unavailable.'))
      .mockResolvedValue(records)
    render(<MemoryRouter><ConfirmationProvider><DashboardPage onNavigate={vi.fn()} /></ConfirmationProvider></MemoryRouter>)

    expect((await screen.findByRole('alert')).textContent).toContain('Records are unavailable.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))
    await waitFor(() => expect(screen.getByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy())
    expect(loadRecords).toHaveBeenCalledTimes(2)
  })
})
