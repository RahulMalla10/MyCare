import { afterEach, describe, expect, it, vi } from 'vitest'
import { act, cleanup, renderHook, waitFor } from '@testing-library/react'
import { api } from './api'
import type { CalendarEvent, CalendarListResponse } from './api'
import { localDateString } from './patientRecords'
import { useCalendarNotifications } from './useCalendarNotifications'
import { disableCalendarAlarmSound, enableCalendarAlarmSound, playCalendarAlarm } from './calendarAlarm'

vi.mock('./calendarAlarm', () => ({
  disableCalendarAlarmSound: vi.fn().mockResolvedValue(undefined),
  enableCalendarAlarmSound: vi.fn().mockResolvedValue(undefined),
  playCalendarAlarm: vi.fn().mockReturnValue(true),
}))

afterEach(() => {
  cleanup()
  vi.clearAllMocks()
  vi.restoreAllMocks()
})

function dueMedicineReminder(): CalendarEvent {
  const now = new Date()
  return {
    id: 8,
    event_type: 'medicine',
    title: 'Personal reminder',
    notes: null,
    start_date: localDateString(now),
    start_time: `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`,
    recurrence: 'daily',
    repeat_days: [],
    recurrence_end_date: null,
    patient_medicine_id: null,
    version: 1,
    created_at: now.toISOString(),
    updated_at: now.toISOString(),
  }
}

function deferredCalendarResponse() {
  let resolve: ((value: CalendarListResponse) => void) | undefined
  const result = new Promise<CalendarListResponse>((complete) => {
    resolve = complete
  })
  return {
    result,
    complete(value: CalendarListResponse) {
      if (!resolve) throw new Error('Calendar request was not started.')
      resolve(value)
    },
  }
}

describe('calendar notification alarm', () => {
  it('does not sound due reminders unless the patient enabled the alarm', async () => {
    vi.spyOn(api, 'listCalendar').mockResolvedValue({
      events: [dueMedicineReminder()],
      completions: [],
    })
    const { result } = renderHook(() => useCalendarNotifications(4))

    await waitFor(() => expect(result.current.dueReminders).toHaveLength(1))

    expect(playCalendarAlarm).not.toHaveBeenCalled()
    expect(result.current.alarmSoundEnabled).toBe(false)
  })

  it('plays the opt-in tone once when a due reminder is detected', async () => {
    const pendingCalendar = deferredCalendarResponse()
    vi.spyOn(api, 'listCalendar').mockReturnValue(pendingCalendar.result)
    const { result } = renderHook(() => useCalendarNotifications(4))

    await act(async () => {
      await result.current.changeAlarmSound(true)
    })
    await act(async () => {
      pendingCalendar.complete({ events: [dueMedicineReminder()], completions: [] })
      await pendingCalendar.result
    })

    await waitFor(() => expect(playCalendarAlarm).toHaveBeenCalledOnce())
    expect(result.current.alarmSoundEnabled).toBe(true)
    expect(result.current.dueReminders).toHaveLength(1)
    expect(enableCalendarAlarmSound).toHaveBeenCalledOnce()
  })

  it('keeps alarm sound disabled when the browser rejects activation', async () => {
    vi.mocked(enableCalendarAlarmSound).mockRejectedValueOnce(new Error('Audio is blocked.'))
    vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [], completions: [] })
    const { result } = renderHook(() => useCalendarNotifications(4))

    await act(async () => {
      await expect(result.current.changeAlarmSound(true)).rejects.toThrow('Audio is blocked.')
    })

    expect(result.current.alarmSoundEnabled).toBe(false)
    expect(disableCalendarAlarmSound).not.toHaveBeenCalled()
  })

  it('requires alarm activation again after the same user signs out and back in', async () => {
    vi.spyOn(api, 'listCalendar').mockResolvedValue({ events: [], completions: [] })
    const { result, rerender } = renderHook(
      ({ userId }) => useCalendarNotifications(userId),
      { initialProps: { userId: 4 as number | null } },
    )

    await act(async () => {
      await result.current.changeAlarmSound(true)
    })
    expect(result.current.alarmSoundEnabled).toBe(true)

    rerender({ userId: null })
    rerender({ userId: 4 })

    expect(result.current.alarmSoundEnabled).toBe(false)
  })
})
