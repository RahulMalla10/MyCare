import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { api } from '../../shared/api'
import { ConfirmationProvider } from '../../shared/ConfirmationDialog'
import type { DoctorVisit, Habits, HistoryEntry, PatientMedicine, PatientProfile } from '../../shared/api'
import { MyHistoryPage } from './MyHistoryPage'

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

const profile: PatientProfile = {
  id: 3,
  full_name: null,
  birth_year: null,
  date_of_birth: null,
  emergency_contact: null,
  version: 1,
  source_type: 'PATIENT_ENTERED',
}

const entry: HistoryEntry = {
  id: 11,
  kind: 'allergy',
  title: 'Pollen',
  details: 'Seasonal symptoms',
  start_date: null,
  end_date: null,
  version: 1,
  created_at: '2026-02-10T10:00:00',
  updated_at: '2026-02-10T10:00:00',
  source_type: 'PATIENT_ENTERED',
}

const medicine: PatientMedicine = {
  id: 12,
  name: 'Example medicine',
  strength: '10 mg',
  frequency: 'As reported',
  still_taking: true,
  version: 1,
  created_at: '2026-02-10T10:00:00',
  updated_at: '2026-02-10T10:00:00',
  source_type: 'PATIENT_ENTERED',
}

const habits: Habits = {
  id: 8,
  activity: null,
  tobacco: null,
  alcohol: null,
  notes: null,
  version: 1,
  updated_at: '2026-02-10T10:00:00',
  source_type: 'PATIENT_ENTERED',
}

const doctorVisits: DoctorVisit[] = []

function mockPageData(entries: HistoryEntry[] = [entry], visits: DoctorVisit[] = []) {
  vi.spyOn(api, 'getProfile').mockResolvedValue(profile)
  vi.spyOn(api, 'listHistory').mockResolvedValue(entries)
  vi.spyOn(api, 'listPatientMedicines').mockResolvedValue([medicine])
  vi.spyOn(api, 'getHabits').mockResolvedValue(habits)
  vi.spyOn(api, 'listDoctorVisits').mockResolvedValue(visits)
}

describe('MyHistoryPage', () => {
  async function confirmAction(label: string) {
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: label }))
  }

  it('shows patient-entered provenance and saves profile changes', async () => {
    mockPageData()
    const onDirtyChange = vi.fn()
    const updateProfile = vi.spyOn(api, 'updateProfile').mockResolvedValue({
      ...profile,
      full_name: 'Maya Example',
      version: 2,
    })

    render(<ConfirmationProvider><MyHistoryPage onDirtyChange={onDirtyChange} /></ConfirmationProvider>)
    const profileSection = await screen.findByRole('region', { name: 'Personal profile' })
    expect(screen.getByRole('heading', { name: 'Medicines you report' })).toBeTruthy()
    expect(screen.getAllByText('You entered this').length).toBeGreaterThan(1)
    expect((within(profileSection).getByLabelText('Date of birth').closest('fieldset') as HTMLFieldSetElement).disabled).toBe(true)

    fireEvent.click(within(profileSection).getByRole('button', { name: 'Edit profile' }))
    fireEvent.change(within(profileSection).getByLabelText('Full name'), {
      target: { value: 'Maya Example' },
    })
    await waitFor(() => expect(onDirtyChange).toHaveBeenCalledWith(true))
    fireEvent.click(within(profileSection).getByRole('button', { name: 'Save changes' }))
    await confirmAction('Save')

    expect(await within(profileSection).findByText('Profile saved.')).toBeTruthy()
    expect(updateProfile).toHaveBeenCalledWith({
      full_name: 'Maya Example',
      date_of_birth: null,
      emergency_contact: null,
      version: 1,
    })
    await waitFor(() => expect(onDirtyChange).toHaveBeenLastCalledWith(false))
  })

  it('creates a dated history entry and displays its source', async () => {
    mockPageData([])
    const created: HistoryEntry = {
      ...entry,
      id: 13,
      kind: 'symptom',
      title: 'Headache',
      details: null,
      start_date: '2025-02-01',
    }
    const createHistory = vi.spyOn(api, 'createHistory').mockResolvedValue(created)
    render(<ConfirmationProvider><MyHistoryPage onDirtyChange={vi.fn()} /></ConfirmationProvider>)

    fireEvent.click(await screen.findByRole('button', { name: 'Add history entry' }))
    fireEvent.change(screen.getByLabelText('Type'), { target: { value: 'symptom' } })
    fireEvent.change(screen.getByLabelText('Title'), { target: { value: 'Headache' } })
    fireEvent.change(screen.getByLabelText('Start date (optional)'), { target: { value: '2025-02-01' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save entry' }))
    await confirmAction('Save')

    expect(await screen.findByRole('heading', { name: 'Headache' })).toBeTruthy()
    expect(createHistory).toHaveBeenCalledWith({
      kind: 'symptom',
      title: 'Headache',
      details: null,
      start_date: '2025-02-01',
      end_date: null,
    })
    expect(screen.getAllByText('You entered this').length).toBeGreaterThan(1)
  })

  it('keeps profile edits visible when saving fails', async () => {
    mockPageData()
    vi.spyOn(api, 'updateProfile').mockRejectedValue(new Error('The profile changed. Reload and try again.'))
    render(<ConfirmationProvider><MyHistoryPage onDirtyChange={vi.fn()} /></ConfirmationProvider>)
    const profileSection = await screen.findByRole('region', { name: 'Personal profile' })

    fireEvent.click(within(profileSection).getByRole('button', { name: 'Edit profile' }))
    fireEvent.change(within(profileSection).getByLabelText('Full name'), {
      target: { value: 'Unsaved name' },
    })
    fireEvent.click(within(profileSection).getByRole('button', { name: 'Save changes' }))
    await confirmAction('Save')

    const alert = await within(profileSection).findByRole('alert')
    const nameInput = within(profileSection).getByLabelText('Full name') as HTMLInputElement
    expect(alert.textContent).toContain('The profile changed.')
    expect(nameInput.value).toBe('Unsaved name')
  })

  it('records doctor visits and their follow-up details', async () => {
    mockPageData([], doctorVisits)
    const created: DoctorVisit = {
      id: 20,
      institution_name: 'City Clinic',
      doctor_name: 'Dr. Lee',
      visit_date: '2025-02-10',
      follow_up_needed: true,
      follow_up_date: '2025-03-10',
      follow_up_notes: 'Bring test results',
      version: 1,
      created_at: '2025-02-10T10:00:00',
      updated_at: '2025-02-10T10:00:00',
      source_type: 'PATIENT_ENTERED',
    }
    const createVisit = vi.spyOn(api, 'createDoctorVisit').mockResolvedValue(created)
    render(<ConfirmationProvider><MyHistoryPage onDirtyChange={vi.fn()} /></ConfirmationProvider>)

    fireEvent.click(await screen.findByRole('button', { name: 'Add doctor visit' }))
    fireEvent.change(screen.getByLabelText('Institution or clinic'), { target: { value: 'City Clinic' } })
    fireEvent.change(screen.getByLabelText('Doctor name'), { target: { value: 'Dr. Lee' } })
    fireEvent.change(screen.getByLabelText('Visit date'), { target: { value: '2025-02-10' } })
    fireEvent.click(screen.getByLabelText('Follow-up planned'))
    fireEvent.change(screen.getByLabelText('Follow-up date (optional)'), { target: { value: '2025-03-10' } })
    fireEvent.change(screen.getByLabelText('Follow-up notes (optional)'), { target: { value: 'Bring test results' } })
    fireEvent.click(screen.getByRole('button', { name: 'Save visit' }))
    await confirmAction('Save')

    expect(await screen.findByText(/Bring test results/)).toBeTruthy()
    expect(createVisit).toHaveBeenCalledWith({
      institution_name: 'City Clinic',
      doctor_name: 'Dr. Lee',
      visit_date: '2025-02-10',
      follow_up_needed: true,
      follow_up_date: '2025-03-10',
      follow_up_notes: 'Bring test results',
    })
  })
})
