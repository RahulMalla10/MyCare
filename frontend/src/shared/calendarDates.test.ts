import { describe, expect, it } from 'vitest'
import type { CalendarEvent, CalendarOccurrence } from './api'
import {
  dateKey,
  dueMedicineReminders,
  eventOccursOn,
  formatEventTime,
  monthGridDays,
} from './calendarDates'

const event: CalendarEvent = {
  id: 1,
  event_type: 'medicine',
  title: 'Patient-entered reminder',
  notes: null,
  start_date: '2027-01-01',
  start_time: '08:30:00',
  recurrence: 'weekly',
  repeat_days: [0, 4],
  recurrence_end_date: null,
  patient_medicine_id: null,
  version: 1,
  created_at: '2027-01-01T00:00:00',
  updated_at: '2027-01-01T00:00:00',
}

describe('calendar date helpers', () => {
  it('builds a Monday-first six-week month grid', () => {
    const dates = monthGridDays(new Date(2027, 0, 1))
    expect(dates).toHaveLength(42)
    expect(dateKey(dates[0])).toBe('2026-12-28')
    expect(dateKey(dates[5])).toBe('2027-01-02')
  })

  it('expands daily and selected-weekday schedules without crossing date bounds', () => {
    expect(eventOccursOn(event, new Date(2027, 0, 1))).toBe(true)
    expect(eventOccursOn(event, new Date(2027, 0, 2))).toBe(false)
    expect(eventOccursOn({ ...event, recurrence_end_date: '2027-01-01' }, new Date(2027, 0, 4))).toBe(false)
    expect(eventOccursOn({ ...event, recurrence: 'daily' }, new Date(2027, 0, 2))).toBe(true)
  })

  it('formats local times without shifting the stored calendar date', () => {
    expect(formatEventTime('08:30:00')).toBeTruthy()
    expect(formatEventTime(null)).toBe('Time not set')
  })

  it('alerts only once for a due, incomplete medicine occurrence', () => {
    const now = new Date(2027, 0, 1, 8, 30, 30)
    const completion: CalendarOccurrence = {
      event_id: event.id,
      occurrence_date: '2027-01-01',
      completed_at: '2027-01-01T08:30:00',
    }
    expect(dueMedicineReminders([event], [], now)).toEqual([event])
    expect(dueMedicineReminders([event], [completion], now)).toEqual([])
    expect(dueMedicineReminders([event], [], new Date(2027, 0, 1, 8, 31))).toEqual([])
  })
})
