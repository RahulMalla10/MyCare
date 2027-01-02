import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { StrictMode } from 'react'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { api } from './shared/api'
import type { Habits, PatientProfile, PatientRecords } from './shared/api'
import App from './App'

const emptyPatientRecords: PatientRecords = {
  profile: null,
  document_count: 0,
  facts: [],
  history_entries: [],
  patient_medicines: [],
  doctor_visits: [],
}

beforeEach(() => {
  window.localStorage.removeItem('mycare-theme')
  vi.spyOn(api, 'patientRecords').mockResolvedValue(emptyPatientRecords)
  vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [], completions: [] })
  vi.spyOn(api, 'listPatientMedicines').mockResolvedValue([])
})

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

describe('authenticated navigation', () => {
  async function confirmAction(label: string) {
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: label }))
  }

  it('checks for a session safely without calling the protected current-user endpoint', async () => {
    const session = vi.spyOn(api, 'session').mockResolvedValue({ user: null })
    const currentUser = vi.spyOn(api, 'me')

    render(
      <StrictMode>
        <MemoryRouter initialEntries={['/login']}>
          <App />
        </MemoryRouter>
      </StrictMode>,
    )

    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy()
    expect(session).toHaveBeenCalledOnce()
    expect(currentUser).not.toHaveBeenCalled()
  })

  it('toggles and remembers the selected color theme', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({ user: null })
    const view = render(
      <MemoryRouter initialEntries={['/login']}>
        <App />
      </MemoryRouter>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'Switch to dark mode' }))
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
    expect(window.localStorage.getItem('mycare-theme')).toBe('dark')

    fireEvent.click(screen.getByRole('button', { name: 'Switch to light mode' }))
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('light'))
    expect(window.localStorage.getItem('mycare-theme')).toBe('light')

    view.unmount()
    window.localStorage.setItem('mycare-theme', 'dark')
    render(
      <MemoryRouter initialEntries={['/login']}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByRole('button', { name: 'Switch to light mode' })).toBeTruthy()
    await waitFor(() => expect(document.documentElement.dataset.theme).toBe('dark'))
  })

  it('asks before discarding unsaved history edits', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({ user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' } })
    vi.spyOn(api, 'listDocuments').mockResolvedValue([])
    vi.spyOn(api, 'getProfile').mockResolvedValue(profile)
    vi.spyOn(api, 'listHistory').mockResolvedValue([])
    vi.spyOn(api, 'listPatientMedicines').mockResolvedValue([])
    vi.spyOn(api, 'getHabits').mockResolvedValue(habits)
    vi.spyOn(api, 'listDoctorVisits').mockResolvedValue([])

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )
    fireEvent.click(await screen.findByRole('button', { name: 'My history' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Edit profile' }))
    fireEvent.change(await screen.findByLabelText('Full name'), {
      target: { value: 'Unsaved change' },
    })

    fireEvent.click(screen.getByRole('button', { name: 'My documents' }))
    const dialog = await screen.findByRole('alertdialog')
    expect(within(dialog).getByText('You have unsaved changes. Leave this page and discard them?')).toBeTruthy()
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.getByRole('heading', { name: 'My history' })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'My documents' }))
    await confirmAction('Leave page')
    await waitFor(() => expect(screen.getByRole('heading', { name: 'No documents yet' })).toBeTruthy())
  })

  it('opens on home and shows account details with deactivation confirmation', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })
    vi.spyOn(api, 'getProfile').mockResolvedValue({ ...profile, full_name: 'Maya Example' })
    const deactivate = vi.spyOn(api, 'deactivateAccount').mockResolvedValue({ status: 'deactivated' })
    vi.spyOn(api, 'login').mockRejectedValue(new Error('Invalid credentials.'))

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Account' }))
    expect(await screen.findByRole('heading', { name: 'Maya Example' })).toBeTruthy()
    expect(screen.getByText(/Joined/)).toBeTruthy()
    fireEvent.click(screen.getByRole('button', { name: 'Deactivate account' }))
    expect((await screen.findByRole('alertdialog')).textContent).toContain('existing password')
    await confirmAction('Continue')
    await confirmAction('Deactivate account')

    await waitFor(() => expect(deactivate).toHaveBeenCalledOnce())
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy()
  })

  it('keeps the calendar integrated into Home and expands it without adding navigation', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy()
    expect(screen.getByRole('complementary', { name: 'Calendar' })).toBeTruthy()
    expect(within(screen.getByRole('navigation', { name: 'Your health records' })).queryByRole('button', { name: 'Calendar' })).toBeNull()
    expect(await screen.findByRole('grid')).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: 'Expand calendar' }))

    expect(await screen.findByLabelText('Current page: Calendar')).toBeTruthy()
    await screen.findByRole('grid')
    expect(screen.getByRole('button', { name: 'Return to overview' })).toBeTruthy()
    expect(within(screen.getByRole('navigation', { name: 'Your health records' })).queryByRole('button', { name: 'Calendar' })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: 'Return to overview' }))
    expect(await screen.findByRole('heading', { name: 'Your health, in one place.' })).toBeTruthy()
  })

  it('opens the expanded calendar from its direct URL', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })

    render(
      <MemoryRouter initialEntries={['/calendar']}>
        <App />
      </MemoryRouter>,
    )

    expect(await screen.findByLabelText('Current page: Calendar')).toBeTruthy()
    await screen.findByRole('grid')
    expect(screen.getByRole('button', { name: 'Return to overview' })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: 'Your health, in one place.' })).toBeNull()
  })

  it('collapses the sidebar and supports an Escape-dismissible mobile navigation drawer', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    await screen.findByRole('heading', { name: 'Your health, in one place.' })
    const collapseButton = screen.getByRole('button', { name: 'Collapse navigation' })
    fireEvent.click(collapseButton)
    expect(screen.getByRole('button', { name: 'Expand navigation' }).getAttribute('aria-expanded')).toBe('false')

    const mobileToggle = screen.getByRole('button', { name: 'Open navigation' })
    fireEvent.click(mobileToggle)
    expect(mobileToggle.getAttribute('aria-expanded')).toBe('true')
    fireEvent.keyDown(document, { key: 'Tab', shiftKey: true })
    const navigation = screen.getByRole('navigation', { name: 'Your health records' })
    expect(document.activeElement).toBe(within(navigation).getByRole('button', { name: 'Ask MyCare' }))

    fireEvent.keyDown(document, { key: 'Escape' })
    await waitFor(() => expect(mobileToggle.getAttribute('aria-expanded')).toBe('false'))
    expect(document.activeElement).toBe(mobileToggle)
  })

  it('navigates to the dedicated medicines page', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })
    vi.spyOn(api, 'listMedicines').mockResolvedValue({
      medicines: [],
      unreviewed_mentions: [],
      patient_medicines: [],
      comparison: { missing: [], extra: [], different: [] },
    })

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'My medicines' }))
    expect(await screen.findByRole('heading', { name: 'My medicines' })).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Documented medicines' })).toBeTruthy()
  })

  it('confirms before signing out', async () => {
    vi.spyOn(api, 'session').mockResolvedValue({
      user: { id: 3, email: 'person@example.com', created_at: '2026-02-10T10:00:00' },
    })
    const logout = vi.spyOn(api, 'logout').mockResolvedValue({ status: 'logged_out' })

    render(
      <MemoryRouter initialEntries={['/']}>
        <App />
      </MemoryRouter>,
    )

    fireEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    const dialog = await screen.findByRole('alertdialog')
    fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(logout).not.toHaveBeenCalled()
    fireEvent.click(screen.getByRole('button', { name: 'Sign out' }))
    await confirmAction('Sign out')
    await waitFor(() => expect(logout).toHaveBeenCalledOnce())
    expect(await screen.findByRole('heading', { name: 'Welcome back' })).toBeTruthy()
  })
})
