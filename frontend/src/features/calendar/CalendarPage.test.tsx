import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { api } from '../../shared/api'
import type { CalendarEvent, MedicineReminderSuggestion } from '../../shared/api'
import { ConfirmationProvider } from '../../shared/ConfirmationDialog'
import { formatCalendarDay } from '../../shared/calendarDates'
import { localDateString } from '../../shared/patientRecords'
import { CalendarPage } from './CalendarPage'

const dialogShowModal = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'showModal')
const dialogClose = Object.getOwnPropertyDescriptor(HTMLDialogElement.prototype, 'close')

function eventForToday(type: CalendarEvent['event_type'] = 'task'): CalendarEvent {
  const now = new Date().toISOString()
  return {
    id: 12,
    event_type: type,
    title: 'Call the clinic',
    notes: null,
    start_date: localDateString(),
    start_time: null,
    recurrence: 'once',
    repeat_days: [],
    recurrence_end_date: null,
    patient_medicine_id: null,
    version: 1,
    created_at: now,
    updated_at: now,
  }
}

beforeEach(() => {
  Object.defineProperty(HTMLDialogElement.prototype, 'showModal', {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.setAttribute('open', '')
    },
  })
  Object.defineProperty(HTMLDialogElement.prototype, 'close', {
    configurable: true,
    value(this: HTMLDialogElement) {
      this.removeAttribute('open')
    },
  })
  vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [], completions: [] })
  vi.spyOn(api, 'listPatientMedicines').mockResolvedValue([])
})

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
  if (dialogShowModal) Object.defineProperty(HTMLDialogElement.prototype, 'showModal', dialogShowModal)
  else Reflect.deleteProperty(HTMLDialogElement.prototype, 'showModal')
  if (dialogClose) Object.defineProperty(HTMLDialogElement.prototype, 'close', dialogClose)
  else Reflect.deleteProperty(HTMLDialogElement.prototype, 'close')
})

function renderCalendar(state: unknown = null) {
  return render(
    <MemoryRouter initialEntries={[{ pathname: '/calendar', state }]}>
      <ConfirmationProvider>
        <CalendarPage />
      </ConfirmationProvider>
    </MemoryRouter>,
  )
}

describe('calendar page', () => {
  it('creates a weekly reminder using the schedule entered by the patient', async () => {
    const create = vi.spyOn(api, 'createCalendarEvent').mockResolvedValue(eventForToday('medicine'))
    renderCalendar()

    fireEvent.click(await screen.findByRole('button', { name: 'Add reminder' }))
    const dialog = await screen.findByRole('dialog')
    fireEvent.change(within(dialog).getByLabelText('Medicine name for this reminder'), {
      target: { value: 'Vitamin D' },
    })
    fireEvent.change(within(dialog).getByLabelText('Time'), { target: { value: '08:30' } })
    fireEvent.change(within(dialog).getByLabelText('Repeat'), { target: { value: 'weekly' } })
    fireEvent.click(within(dialog).getByLabelText('Mon'))
    fireEvent.click(within(dialog).getByLabelText('Wed'))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save calendar item' }))

    await waitFor(() => expect(create).toHaveBeenCalledOnce())
    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      event_type: 'medicine',
      title: 'Vitamin D',
      start_date: localDateString(),
      start_time: '08:30',
      recurrence: 'weekly',
      repeat_days: [0, 2],
      patient_medicine_id: null,
    }))
  })

  it('closes the reminder form with Escape', async () => {
    renderCalendar()
    fireEvent.click(await screen.findByRole('button', { name: 'Add reminder' }))
    const dialog = await screen.findByRole('dialog')

    fireEvent.keyDown(dialog, { key: 'Escape' })

    await waitFor(() => expect(dialog.hasAttribute('open')).toBe(false))
  })

  it('requires the patient to review the source and choose a schedule before saving an AI suggestion', async () => {
    const suggestion: MedicineReminderSuggestion = {
      medicine_name: 'Atorvastatin',
      instruction_quote: 'Atorvastatin 10 mg once daily at night',
      instruction_date: null,
      date_quote: null,
      timing_quote: 'at night',
      suggested_time: null,
      frequency_quote: 'once daily',
      suggested_recurrence: 'daily',
      source: {
        document_id: 9,
        document_title: 'Prescription',
        document_date: '2026-02-24',
        page_no: 1,
      },
    }
    const create = vi.spyOn(api, 'createCalendarEvent').mockResolvedValue(eventForToday('medicine'))
    renderCalendar({ medicineReminder: suggestion })

    await screen.findByRole('grid')
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(`“${suggestion.instruction_quote}”`)).toBeTruthy()
    expect((within(dialog).getByLabelText('Date') as HTMLInputElement).value).toBe('')
    expect((within(dialog).getByLabelText('Repeat') as HTMLSelectElement).value).toBe('daily')
    expect((within(dialog).getByLabelText('Time') as HTMLInputElement).value).toBe('')
    expect(create).not.toHaveBeenCalled()

    fireEvent.change(within(dialog).getByLabelText('Date'), { target: { value: '2026-03-01' } })
    fireEvent.change(within(dialog).getByLabelText('Time'), { target: { value: '20:00' } })
    fireEvent.change(within(dialog).getByLabelText('Repeat'), { target: { value: 'once' } })
    fireEvent.click(within(dialog).getByLabelText(/I reviewed the full source/))
    fireEvent.click(within(dialog).getByRole('button', { name: 'Save calendar item' }))

    await waitFor(() => expect(create).toHaveBeenCalledOnce())
    expect(create).toHaveBeenCalledWith(expect.objectContaining({
      event_type: 'medicine',
      title: 'Atorvastatin',
      start_date: '2026-03-01',
      start_time: '20:00',
      recurrence: 'once',
      notes: expect.stringContaining(suggestion.instruction_quote),
    }))
  })

  it('prefills only an explicit source clock time and leaves the reminder date unset', async () => {
    const suggestion: MedicineReminderSuggestion = {
      medicine_name: 'Atorvastatin',
      instruction_quote: 'Atorvastatin 10 mg once daily at 8:30 PM',
      instruction_date: '2026-02-24',
      date_quote: '2026-02-24',
      timing_quote: 'at 8:30 PM',
      suggested_time: '20:30',
      frequency_quote: 'once daily',
      suggested_recurrence: 'daily',
      source: {
        document_id: 9,
        document_title: 'Prescription',
        document_date: '2026-02-24',
        page_no: 1,
      },
    }
    renderCalendar({ medicineReminder: suggestion })

    const dialog = await screen.findByRole('dialog')
    expect((within(dialog).getByLabelText('Date') as HTMLInputElement).value).toBe('')
    expect((within(dialog).getByLabelText('Time') as HTMLInputElement).value).toBe('20:30')
    expect((within(dialog).getByLabelText('Repeat') as HTMLSelectElement).value).toBe('daily')

    fireEvent.change(within(dialog).getByLabelText('Time'), { target: { value: '21:00' } })
    expect((within(dialog).getByLabelText('Time') as HTMLInputElement).value).toBe('21:00')
  })

  it('saves completion as a patient-marked occurrence', async () => {
    const todayEvent = eventForToday()
    vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [todayEvent], completions: [] })
    const setOccurrence = vi.spyOn(api, 'setCalendarOccurrence').mockResolvedValue({
      event_id: todayEvent.id,
      occurrence_date: todayEvent.start_date,
      completed: true,
      completed_at: new Date().toISOString(),
    })
    renderCalendar()

    const checkbox = await screen.findByRole('checkbox', {
      name: `Mark ${todayEvent.title} complete on ${todayEvent.start_date}`,
    })
    fireEvent.click(checkbox)
    const confirmation = await screen.findByRole('alertdialog')
    fireEvent.click(within(confirmation).getByRole('button', { name: 'Mark complete' }))

    await waitFor(() => expect(setOccurrence).toHaveBeenCalledWith(todayEvent.id, todayEvent.start_date, true))
    expect(await screen.findByText('Marked complete by you.')).toBeTruthy()
  })

  it('does not save a completion when the patient cancels confirmation', async () => {
    const todayEvent = eventForToday()
    vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [todayEvent], completions: [] })
    const setOccurrence = vi.spyOn(api, 'setCalendarOccurrence')
    renderCalendar()

    fireEvent.click(await screen.findByRole('checkbox', {
      name: `Mark ${todayEvent.title} complete on ${todayEvent.start_date}`,
    }))
    const confirmation = await screen.findByRole('alertdialog')
    fireEvent.click(within(confirmation).getByRole('button', { name: 'Cancel' }))

    expect(setOccurrence).not.toHaveBeenCalled()
    expect((screen.getByRole('checkbox', {
      name: `Mark ${todayEvent.title} complete on ${todayEvent.start_date}`,
    }) as HTMLInputElement).checked).toBe(false)
  })

  it('supports moving between calendar days with arrow keys', async () => {
    renderCalendar()
    const today = new Date()
    const nextDay = new Date(today)
    nextDay.setDate(today.getDate() + 1)
    const todayButton = await screen.findByRole('button', { name: formatCalendarDay(today) })

    todayButton.focus()
    fireEvent.keyDown(todayButton, { key: 'ArrowRight' })

    const nextDayButton = screen.getByRole('button', { name: formatCalendarDay(nextDay) })
    await waitFor(() => expect(document.activeElement).toBe(nextDayButton))
    expect(nextDayButton.closest('[role="gridcell"]')?.getAttribute('aria-selected')).toBe('true')
  })
})
