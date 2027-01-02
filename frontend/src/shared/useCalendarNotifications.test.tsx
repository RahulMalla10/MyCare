import { afterEach, describe, expect, it, vi } from 'vitest'
import { cleanup, renderHook, waitFor } from '@testing-library/react'
import { api } from './api'
import type { CalendarEvent } from './api'
import { localDateString } from './patientRecords'
import { useCalendarNotifications } from './useCalendarNotifications'

function reminderForCurrentMinute(): CalendarEvent {
  const now = new Date()
  const pad = (value: number) => String(value).padStart(2, '0')
  return {
    id: 34,
    event_type: 'medicine',
    title: 'Patient-entered reminder',
    notes: null,
    start_date: localDateString(now),
    start_time: `${pad(now.getHours())}:${pad(now.getMinutes())}:00`,
    recurrence: 'once',
    repeat_days: [],
    recurrence_end_date: null,
    patient_medicine_id: null,
    version: 1,
    created_at: now.toISOString(),
    updated_at: now.toISOString(),
  }
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('calendar reminder notifications', () => {
  it('shows an in-app reminder for a scheduled, incomplete occurrence', async () => {
    const event = reminderForCurrentMinute()
    vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [event], completions: [] })
    const { result } = renderHook(() => useCalendarNotifications(7))

    await waitFor(() => {
      expect(result.current.dueReminders).toEqual([{
        key: `${event.id}:${event.start_date}`,
        title: event.title,
        startTime: event.start_time,
      }])
    })
  })
})
