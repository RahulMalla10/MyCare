import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { api } from '../../shared/api'
import type { DocumentMedicine, MedicineListResponse, MedicineRecord, StripCheckResult } from '../../shared/api'
import { MedicinesPage } from './MedicinesPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const record: MedicineRecord = {
  fact_id: 'F20',
  label: 'metformin increased',
  value: '1000 mg twice daily, with meals',
  unit: 'mg',
  event_date: '2026-05-12',
  action: 'increased',
  snippet: 'Metformin increased to 1000 mg twice daily.',
  statement_type: 'clinician_instruction',
  source: {
    fact_id: 'F20',
    document_id: 5,
    document_title: 'Visit note',
    document_date: '2026-05-12',
    page_no: 1,
  },
}

const patientReport: MedicineRecord = {
  ...record,
  fact_id: 'F31',
  label: 'patient-reported metformin',
  value: '500 mg twice daily',
  event_date: '2026-07-19',
  action: 'instruction',
  statement_type: 'patient_report_in_document',
}

const medicine: DocumentMedicine = {
  name: 'Metformin',
  status: 'current',
  needs_confirmation: true,
  latest_instruction: record,
  status_evidence: record,
  instruction_history: [record],
  patient_reports: [patientReport],
  course_end_date: null,
}

const pageData: MedicineListResponse = {
  medicines: [medicine],
  unreviewed_mentions: [],
  patient_medicines: [],
  comparison: { missing: ['Metformin'], extra: [], different: [] },
}

describe('MedicinesPage', () => {
  it('shows dated instructions, patient reports, and navigable source references', async () => {
    vi.spyOn(api, 'listMedicines').mockResolvedValue(pageData)

    render(<MedicinesPage />)

    expect(await screen.findByRole('heading', { name: 'My medicines' })).toBeTruthy()
    expect(screen.getByText('Current in documented instructions')).toBeTruthy()
    expect(screen.getByText(/Records differ/)).toBeTruthy()
    expect(screen.getByText(/Patient report/)).toBeTruthy()
    expect(screen.getAllByRole('link', { name: /Visit note, page 1/ })[0].getAttribute('href'))
      .toBe('/api/v1/documents/5/file#page=1')
  })

  it('shows medicines from a newly uploaded prescription as unreviewed text, not confirmed instructions', async () => {
    vi.spyOn(api, 'listMedicines').mockResolvedValue({
      ...pageData,
      medicines: [],
      unreviewed_mentions: [{
        name: 'Atorvastatin',
        excerpt: 'Atorvastatin 10 mg once daily at night',
        source: {
          document_id: 9,
          document_title: 'Prescription',
          document_date: '2026-02-24',
          page_no: 1,
        },
      }],
      comparison: { missing: [], extra: [], different: [] },
    })

    render(<MedicinesPage />)

    expect(await screen.findByRole('heading', { name: 'Atorvastatin' })).toBeTruthy()
    expect(screen.getByText('Unreviewed text')).toBeTruthy()
    expect(screen.getByText(/not confirmed instructions/)).toBeTruthy()
    expect(screen.queryByText('Current in documented instructions')).toBeNull()
  })

  it('shows the strip check result without giving medicine-taking advice', async () => {
    vi.spyOn(api, 'listMedicines').mockResolvedValue(pageData)
    const result: StripCheckResult = {
      verdict: 'current_check',
      message: 'This is an information check only; it does not tell you what to do.',
      medicine,
    }
    const checkMedicine = vi.spyOn(api, 'checkMedicine').mockResolvedValue(result)

    render(<MedicinesPage />)
    fireEvent.change(await screen.findByLabelText('Medicine name'), { target: { value: 'Metformin' } })
    fireEvent.change(screen.getByLabelText('Strength on the strip (optional)'), { target: { value: '500 mg' } })
    fireEvent.click(screen.getByRole('button', { name: 'Compare with records' }))

    expect(await screen.findByRole('heading', { name: 'Needs confirmation against the records' })).toBeTruthy()
    expect(checkMedicine).toHaveBeenCalledWith({ name: 'Metformin', strength: '500 mg' })
    expect(screen.getByText(/does not tell you what to do/)).toBeTruthy()
  })

  it('allows retry when medicine records fail to load', async () => {
    const listMedicines = vi.spyOn(api, 'listMedicines')
      .mockRejectedValueOnce(new Error('Records are unavailable.'))
      .mockResolvedValueOnce(pageData)

    render(<MedicinesPage />)
    expect((await screen.findByRole('alert')).textContent).toContain('Records are unavailable.')
    fireEvent.click(screen.getByRole('button', { name: 'Retry' }))

    await waitFor(() => expect(listMedicines).toHaveBeenCalledTimes(2))
    expect(await screen.findByRole('heading', { name: 'My medicines' })).toBeTruthy()
  })
})
